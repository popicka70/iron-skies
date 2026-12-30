using System;
using System.Buffers.Binary;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// Compact quantized extended damage wire frame (<see cref="DamageExtNetProtocol.TypeAirframeDamageExt"/> = 56,
/// Spec 0160 / ADR-0068 Pillar 5). Pure value type so encode/decode/apply allocate 0 bytes.
/// </summary>
public struct NetAirframeDamageExt
{
    public const int MovableSurfaceCount = 7;
    public const int MaxEngines = AirframeDamageState.MaxEngines;
    public const int MaxFuelZones = AirframeDamageState.MaxFuelZones;
    public const int MaxFireSlots = AirframeDamageState.MaxFireSlots;

    public const byte FlagTrimElevLost = 1 << 0;
    public const byte FlagTrimAilLost = 1 << 1;
    public const byte FlagTrimRudLost = 1 << 2;
    public const byte FlagCableRedundancyDegraded = 1 << 3;
    public const byte FlagControlRunDamaged = 1 << 4;

    public const byte FireAlertFirewallBreached = 1 << 0;
    public const byte FireAlertAmmoCookOff = 1 << 1;

    public byte PlayerId;
    public byte RevisionLo;
    public byte SectionMask;

    // Section 0 (5 B): 7 signed 5-bit [-15..+15] jammed deflections + 5-bit trim/cable flags.
    // Surface order: 0=AilL, 1=AilR, 2=ElevL, 3=ElevR, 4=Rud, 5=FlapL, 6=FlapR.
    public sbyte JamAilL;
    public sbyte JamAilR;
    public sbyte JamElevL;
    public sbyte JamElevR;
    public sbyte JamRud;
    public sbyte JamFlapL;
    public sbyte JamFlapR;
    public byte TrimAndCableFlags;

    // Section 1 (6 B): 4 x (4-bit wear | 2-bit coolant tier | 2-bit oil tier), 3 x 4-bit tank leak, 4-bit windscreen oil.
    public byte EngineWearLeak0;
    public byte EngineWearLeak1;
    public byte EngineWearLeak2;
    public byte EngineWearLeak3;
    public byte TankLeakNibble0;
    public byte TankLeakNibble1;
    public byte TankLeakNibble2;
    public byte WindscreenOilNibble;

    // Section 2 (6 B): 7 fire slots (4 eng + 3 zones) x (2-bit FireClass + 4-bit Intensity), 4-bit ext mask, 2-bit alerts.
    // Stored per slot as: bits 0..1 = class2Bit, bits 2..5 = intensityNibble (0..15).
    public byte FireSlot0;
    public byte FireSlot1;
    public byte FireSlot2;
    public byte FireSlot3;
    public byte FireSlot4;
    public byte FireSlot5;
    public byte FireSlot6;
    public byte ExtinguisherDischargingMask;
    public byte FireAlertFlags;

    // Section 3 (3 B): 4-bit L/R SparTempC, 4-bit L/R WingFatigue, 4-bit FlutterFatigue, 4-bit CockpitSmokeHeat.
    public byte SparTempNibbleL;
    public byte SparTempNibbleR;
    public byte WingFatigueNibbleL;
    public byte WingFatigueNibbleR;
    public byte FlutterFatigueNibble;
    public byte CockpitSmokeHeatNibble;

    // Section 4 (4 B): 3 x 4-bit TankFuelFraction, 4 x 3-bit DeadCylinders, 4 x 2-bit ExtinguisherCharges.
    public byte TankFuelNibble0;
    public byte TankFuelNibble1;
    public byte TankFuelNibble2;
    public byte DeadCylinders0;
    public byte DeadCylinders1;
    public byte DeadCylinders2;
    public byte DeadCylinders3;
    public byte ExtinguisherCharges0;
    public byte ExtinguisherCharges1;
    public byte ExtinguisherCharges2;
    public byte ExtinguisherCharges3;

    public static AirframePartId SurfacePartAt(int index) => index switch
    {
        0 => AirframePartId.AileronL,
        1 => AirframePartId.AileronR,
        2 => AirframePartId.ElevatorL,
        3 => AirframePartId.ElevatorR,
        4 => AirframePartId.Rudder,
        5 => AirframePartId.FlapL,
        _ => AirframePartId.FlapR,
    };

    public readonly sbyte GetJamQuantized(int surfaceIndex) => surfaceIndex switch
    {
        0 => JamAilL,
        1 => JamAilR,
        2 => JamElevL,
        3 => JamElevR,
        4 => JamRud,
        5 => JamFlapL,
        6 => JamFlapR,
        _ => 0,
    };

    public void SetJamQuantized(int surfaceIndex, sbyte quantized)
    {
        sbyte c = (sbyte)System.Math.Clamp((int)quantized, -15, 15);
        switch (surfaceIndex)
        {
            case 0: JamAilL = c; break;
            case 1: JamAilR = c; break;
            case 2: JamElevL = c; break;
            case 3: JamElevR = c; break;
            case 4: JamRud = c; break;
            case 5: JamFlapL = c; break;
            case 6: JamFlapR = c; break;
        }
    }

    public readonly double GetJammedDeflection(int surfaceIndex) => GetJamQuantized(surfaceIndex) / 15.0;

    public readonly byte GetEngineWearLeakByte(int engineIndex) => engineIndex switch
    {
        0 => EngineWearLeak0,
        1 => EngineWearLeak1,
        2 => EngineWearLeak2,
        3 => EngineWearLeak3,
        _ => 0,
    };

    public void SetEngineWearLeakByte(int engineIndex, byte packed)
    {
        switch (engineIndex)
        {
            case 0: EngineWearLeak0 = packed; break;
            case 1: EngineWearLeak1 = packed; break;
            case 2: EngineWearLeak2 = packed; break;
            case 3: EngineWearLeak3 = packed; break;
        }
    }

    public readonly double GetEngineThermalWear(int engineIndex) => (GetEngineWearLeakByte(engineIndex) & 0x0F) / 15.0;
    public readonly byte GetCoolantLeakTier(int engineIndex) => (byte)((GetEngineWearLeakByte(engineIndex) >> 4) & 0x03);
    public readonly byte GetOilLeakTier(int engineIndex) => (byte)((GetEngineWearLeakByte(engineIndex) >> 6) & 0x03);

    public readonly double GetTankLeakAreaCm2(int zone) => zone switch
    {
        0 => DamageExtNetProtocol.DequantizeTankLeakCm2(TankLeakNibble0),
        1 => DamageExtNetProtocol.DequantizeTankLeakCm2(TankLeakNibble1),
        2 => DamageExtNetProtocol.DequantizeTankLeakCm2(TankLeakNibble2),
        _ => 0.0,
    };

    public readonly double WindscreenOilFraction =>
        (WindscreenOilNibble & 0x0F) / 15.0 * AirframeDamageState.MaxWindscreenOil;

    public readonly byte GetFireSlotPacked(int slot) => slot switch
    {
        0 => FireSlot0,
        1 => FireSlot1,
        2 => FireSlot2,
        3 => FireSlot3,
        4 => FireSlot4,
        5 => FireSlot5,
        6 => FireSlot6,
        _ => 0,
    };

    public void SetFireSlotPacked(int slot, byte packed)
    {
        byte masked = (byte)(packed & 0x3F);
        switch (slot)
        {
            case 0: FireSlot0 = masked; break;
            case 1: FireSlot1 = masked; break;
            case 2: FireSlot2 = masked; break;
            case 3: FireSlot3 = masked; break;
            case 4: FireSlot4 = masked; break;
            case 5: FireSlot5 = masked; break;
            case 6: FireSlot6 = masked; break;
        }
    }

    public readonly double GetFireIntensity(int slot)
    {
        int n = (GetFireSlotPacked(slot) >> 2) & 0x0F;
        return n / 15.0;
    }

    public readonly FireClass GetFireClass(int slot)
    {
        byte packed = GetFireSlotPacked(slot);
        int n = (packed >> 2) & 0x0F;
        if (n == 0)
        {
            return FireClass.None;
        }
        return (FireClass)((packed & 0x03) + 1);
    }

    public readonly bool FirewallBreached => (FireAlertFlags & FireAlertFirewallBreached) != 0;
    public readonly bool AmmoCookOffActive => (FireAlertFlags & FireAlertAmmoCookOff) != 0;

    public readonly double GetSparTempC(int side) =>
        DamageExtNetProtocol.DequantizeSparTempC(side == 0 ? SparTempNibbleL : SparTempNibbleR);

    public readonly double GetWingFatigue(int side) =>
        ((side == 0 ? WingFatigueNibbleL : WingFatigueNibbleR) & 0x0F) / 15.0 * AirframeDamageState.MaxWingFatigue;

    public readonly double FlutterFatigue => (FlutterFatigueNibble & 0x0F) / 15.0;

    public readonly double CockpitSmokeHeatFraction => (CockpitSmokeHeatNibble & 0x0F) / 15.0;

    public readonly double CockpitTempC => DamageExtNetProtocol.DequantizeCockpitTempC(CockpitSmokeHeatNibble);

    public readonly double GetTankFuelFraction(int zone) => zone switch
    {
        0 => (TankFuelNibble0 & 0x0F) / 15.0,
        1 => (TankFuelNibble1 & 0x0F) / 15.0,
        2 => (TankFuelNibble2 & 0x0F) / 15.0,
        _ => 0.0,
    };

    public readonly byte GetDeadCylinders(int engineIndex) => engineIndex switch
    {
        0 => (byte)(DeadCylinders0 & 0x07),
        1 => (byte)(DeadCylinders1 & 0x07),
        2 => (byte)(DeadCylinders2 & 0x07),
        3 => (byte)(DeadCylinders3 & 0x07),
        _ => 0,
    };

    public readonly byte GetExtinguisherCharges(int engineIndex) => engineIndex switch
    {
        0 => (byte)(ExtinguisherCharges0 & 0x03),
        1 => (byte)(ExtinguisherCharges1 & 0x03),
        2 => (byte)(ExtinguisherCharges2 & 0x03),
        3 => (byte)(ExtinguisherCharges3 & 0x03),
        _ => 0,
    };

    public readonly bool SectionEquals(int sectionBitIndex, in NetAirframeDamageExt other) => sectionBitIndex switch
    {
        0 => JamAilL == other.JamAilL && JamAilR == other.JamAilR
            && JamElevL == other.JamElevL && JamElevR == other.JamElevR
            && JamRud == other.JamRud && JamFlapL == other.JamFlapL && JamFlapR == other.JamFlapR
            && TrimAndCableFlags == other.TrimAndCableFlags,
        1 => EngineWearLeak0 == other.EngineWearLeak0 && EngineWearLeak1 == other.EngineWearLeak1
            && EngineWearLeak2 == other.EngineWearLeak2 && EngineWearLeak3 == other.EngineWearLeak3
            && TankLeakNibble0 == other.TankLeakNibble0 && TankLeakNibble1 == other.TankLeakNibble1
            && TankLeakNibble2 == other.TankLeakNibble2 && WindscreenOilNibble == other.WindscreenOilNibble,
        2 => FireSlot0 == other.FireSlot0 && FireSlot1 == other.FireSlot1
            && FireSlot2 == other.FireSlot2 && FireSlot3 == other.FireSlot3
            && FireSlot4 == other.FireSlot4 && FireSlot5 == other.FireSlot5
            && FireSlot6 == other.FireSlot6 && ExtinguisherDischargingMask == other.ExtinguisherDischargingMask
            && FireAlertFlags == other.FireAlertFlags,
        3 => SparTempNibbleL == other.SparTempNibbleL && SparTempNibbleR == other.SparTempNibbleR
            && WingFatigueNibbleL == other.WingFatigueNibbleL && WingFatigueNibbleR == other.WingFatigueNibbleR
            && FlutterFatigueNibble == other.FlutterFatigueNibble && CockpitSmokeHeatNibble == other.CockpitSmokeHeatNibble,
        4 => TankFuelNibble0 == other.TankFuelNibble0 && TankFuelNibble1 == other.TankFuelNibble1
            && TankFuelNibble2 == other.TankFuelNibble2
            && DeadCylinders0 == other.DeadCylinders0 && DeadCylinders1 == other.DeadCylinders1
            && DeadCylinders2 == other.DeadCylinders2 && DeadCylinders3 == other.DeadCylinders3
            && ExtinguisherCharges0 == other.ExtinguisherCharges0 && ExtinguisherCharges1 == other.ExtinguisherCharges1
            && ExtinguisherCharges2 == other.ExtinguisherCharges2 && ExtinguisherCharges3 == other.ExtinguisherCharges3,
        _ => true,
    };

    /// <summary>Populates a quantized extended damage frame directly from authoritative state (0 B alloc).</summary>
    public static NetAirframeDamageExt PopulateFrom(
        byte playerId,
        AirframeDamageState state,
        AircraftSimulator? sim = null,
        byte sectionMask = DamageExtNetProtocol.AllSectionsMask)
    {
        var ext = new NetAirframeDamageExt
        {
            PlayerId = playerId,
            RevisionLo = (byte)(state.Revision & 0xFF),
            SectionMask = (byte)(sectionMask & DamageExtNetProtocol.AllSectionsMask),
        };

        if ((ext.SectionMask & DamageExtNetProtocol.SectionJammedControls) != 0)
        {
            for (int i = 0; i < MovableSurfaceCount; i++)
            {
                AirframePartId part = SurfacePartAt(i);
                double defl = state.IsJammed(part) ? state.JammedDeflection(part) : 0.0;
                ext.SetJamQuantized(i, DamageExtNetProtocol.QuantizeSigned5Bit(defl));
            }

            byte flags = 0;
            if (state.EffectiveTrimTabAuthority(0) < 0.5) flags |= FlagTrimElevLost;
            if (state.EffectiveTrimTabAuthority(1) < 0.5) flags |= FlagTrimAilLost;
            if (state.EffectiveTrimTabAuthority(2) < 0.5) flags |= FlagTrimRudLost;
            if (state.GetCableRedundancy(0) < state.InitialCableRedundancy(0)
                || state.GetCableRedundancy(1) < state.InitialCableRedundancy(1)
                || state.GetCableRedundancy(2) < state.InitialCableRedundancy(2))
            {
                flags |= FlagCableRedundancyDegraded;
            }
            if (state.HasAnyExplicitControlRunDamage()) flags |= FlagControlRunDamaged;
            ext.TrimAndCableFlags = flags;
        }

        if ((ext.SectionMask & DamageExtNetProtocol.SectionWearAndLeaks) != 0)
        {
            int engCount = state.EngineCount;
            for (int e = 0; e < MaxEngines; e++)
            {
                double wear = sim is not null && e < sim.EngineCount
                    ? sim.EngineThermalWearAt(e)
                    : state.EngineThermalWearAt(e);
                byte wearNibble = DamageExtNetProtocol.QuantizeNibble01(wear);
                byte cTier = e < engCount
                    ? DamageExtNetProtocol.QuantizeCoolantLeakTier(state.EngineCoolantLeakRateAt(e))
                    : (byte)0;
                byte oTier = e < engCount
                    ? DamageExtNetProtocol.QuantizeOilLeakTier(state.EngineOilLeakRateAt(e))
                    : (byte)0;
                ext.SetEngineWearLeakByte(e, (byte)((wearNibble & 0x0F) | ((cTier & 0x03) << 4) | ((oTier & 0x03) << 6)));
            }

            ext.TankLeakNibble0 = DamageExtNetProtocol.QuantizeTankLeakCm2(state.TankLeakAreaCm2(0));
            ext.TankLeakNibble1 = DamageExtNetProtocol.QuantizeTankLeakCm2(state.TankLeakAreaCm2(1));
            ext.TankLeakNibble2 = DamageExtNetProtocol.QuantizeTankLeakCm2(state.TankLeakAreaCm2(2));
            ext.WindscreenOilNibble = DamageExtNetProtocol.QuantizeNibble01(
                state.WindscreenOilFraction / AirframeDamageState.MaxWindscreenOil);
        }

        if ((ext.SectionMask & DamageExtNetProtocol.SectionFireAndAgent) != 0)
        {
            int engCount = state.EngineCount;
            for (int e = 0; e < MaxEngines; e++)
            {
                double intensity = e < engCount ? state.EngineFireIntensity(e) : 0.0;
                FireClass fc = e < engCount ? state.EngineFireClassAt(e) : FireClass.None;
                ext.SetFireSlotPacked(e, DamageExtNetProtocol.PackFireSlot(fc, intensity));
            }
            for (int z = 0; z < MaxFuelZones; z++)
            {
                ext.SetFireSlotPacked(MaxEngines + z,
                    DamageExtNetProtocol.PackFireSlot(state.ZoneFireClassAt(z), state.ZoneFire(z)));
            }

            ext.ExtinguisherDischargingMask = (byte)(state.EngineExtinguisherActiveMask & 0x0F);
            byte alerts = 0;
            bool fwBreached = state.HasEvent(AirframeDamageEventFlags.FirewallBreached);
            for (int e = 0; e < engCount && !fwBreached; e++)
            {
                if (state.FirewallIntegrityAt(e) <= 0.0)
                {
                    fwBreached = true;
                }
            }
            if (fwBreached) alerts |= FireAlertFirewallBreached;
            if (state.HasEvent(AirframeDamageEventFlags.AmmoCookOff)) alerts |= FireAlertAmmoCookOff;
            ext.FireAlertFlags = alerts;
        }

        if ((ext.SectionMask & DamageExtNetProtocol.SectionSparAndCabin) != 0)
        {
            ext.SparTempNibbleL = DamageExtNetProtocol.QuantizeSparTempC(state.SparTemperatureC(0));
            ext.SparTempNibbleR = DamageExtNetProtocol.QuantizeSparTempC(state.SparTemperatureC(1));
            ext.WingFatigueNibbleL = DamageExtNetProtocol.QuantizeNibble01(
                state.WingFatigue(0) / AirframeDamageState.MaxWingFatigue);
            ext.WingFatigueNibbleR = DamageExtNetProtocol.QuantizeNibble01(
                state.WingFatigue(1) / AirframeDamageState.MaxWingFatigue);
            ext.FlutterFatigueNibble = DamageExtNetProtocol.QuantizeNibble01(state.FlutterFatigue);
            bool smoke = state.IsEquipmentFailed(EquipmentFailureFlags.CockpitSmoke);
            ext.CockpitSmokeHeatNibble = DamageExtNetProtocol.QuantizeCockpitTempAndSmoke(
                state.CockpitTemperatureC, smoke);
        }

        if ((ext.SectionMask & DamageExtNetProtocol.SectionTanksCylsExt) != 0)
        {
            ext.TankFuelNibble0 = DamageExtNetProtocol.QuantizeNibble01(state.TankFuelFraction(0));
            ext.TankFuelNibble1 = DamageExtNetProtocol.QuantizeNibble01(state.TankFuelFraction(1));
            ext.TankFuelNibble2 = DamageExtNetProtocol.QuantizeNibble01(state.TankFuelFraction(2));
            ext.DeadCylinders0 = (byte)System.Math.Clamp(state.EngineDeadCylindersAt(0), 0, 7);
            ext.DeadCylinders1 = (byte)System.Math.Clamp(state.EngineDeadCylindersAt(1), 0, 7);
            ext.DeadCylinders2 = (byte)System.Math.Clamp(state.EngineDeadCylindersAt(2), 0, 7);
            ext.DeadCylinders3 = (byte)System.Math.Clamp(state.EngineDeadCylindersAt(3), 0, 7);
            ext.ExtinguisherCharges0 = (byte)System.Math.Clamp((int)state.EngineExtinguisherChargesAt(0), 0, 3);
            ext.ExtinguisherCharges1 = (byte)System.Math.Clamp((int)state.EngineExtinguisherChargesAt(1), 0, 3);
            ext.ExtinguisherCharges2 = (byte)System.Math.Clamp((int)state.EngineExtinguisherChargesAt(2), 0, 3);
            ext.ExtinguisherCharges3 = (byte)System.Math.Clamp((int)state.EngineExtinguisherChargesAt(3), 0, 3);
        }

        return ext;
    }

    public readonly void ApplyTo(AirframeDamageState state) => state.ApplyExtWireState(in this);
}

/// <summary>
/// Client -&gt; server aircraft systems control frame (<see cref="DamageExtNetProtocol.TypeInputSystems"/> = 57,
/// 10 B fixed; Spec 0160 / ADR-0068 Pillar 5). Additive over legacy input types 1/12/14/15/30.
/// </summary>
public readonly record struct SystemsInputFrame(
    uint Sequence,
    FuelSelectorMode FuelSelector,
    bool Crossfeed,
    byte BoostPumpMask,
    byte EngineFuelShutoffMask,
    byte EngineFeatherMask,
    byte EngineExtinguishMask,
    byte Flags = 0)
{
    public const byte FlagExtinguishGeneral = 1 << 0;
    public const byte FlagFeatherMaskValid = 1 << 1;

    public static SystemsInputFrame FromControls(
        uint sequence,
        in Controls controls,
        byte engineFeatherMask = 0,
        bool featherMaskValid = false)
    {
        byte flags = 0;
        if (controls.Extinguish) flags |= FlagExtinguishGeneral;
        if (featherMaskValid) flags |= FlagFeatherMaskValid;
        return new SystemsInputFrame(
            Sequence: sequence,
            FuelSelector: controls.FuelSelector,
            Crossfeed: controls.FuelSelector == FuelSelectorMode.Crossfeed,
            BoostPumpMask: (byte)(controls.BoostPumpMask & 0x07),
            EngineFuelShutoffMask: (byte)(controls.FuelShutoffMask & 0x0F),
            EngineFeatherMask: (byte)(engineFeatherMask & 0x0F),
            EngineExtinguishMask: (byte)(controls.EngineExtinguishMask & 0x0F),
            Flags: flags);
    }

    public Controls ApplyToControls(in Controls existing)
    {
        FuelSelectorMode selector = Crossfeed && FuelSelector == FuelSelectorMode.All
            ? FuelSelectorMode.Crossfeed
            : FuelSelector;
        return existing with
        {
            FuelSelector = selector,
            BoostPumpMask = (byte)(BoostPumpMask & 0x07),
            FuelShutoffMask = (byte)(EngineFuelShutoffMask & 0x0F),
            EngineExtinguishMask = (byte)(EngineExtinguishMask & 0x0F),
            Extinguish = existing.Extinguish || (Flags & FlagExtinguishGeneral) != 0,
        };
    }

    public bool PayloadEquals(in SystemsInputFrame other) =>
        FuelSelector == other.FuelSelector
        && Crossfeed == other.Crossfeed
        && (BoostPumpMask & 0x07) == (other.BoostPumpMask & 0x07)
        && (EngineFuelShutoffMask & 0x0F) == (other.EngineFuelShutoffMask & 0x0F)
        && (EngineFeatherMask & 0x0F) == (other.EngineFeatherMask & 0x0F)
        && (EngineExtinguishMask & 0x0F) == (other.EngineExtinguishMask & 0x0F)
        && Flags == other.Flags;
}

/// <summary>
/// Standalone zero-allocation wire codec for Spec 0160 additive packets
/// (<see cref="TypeAirframeDamageExt"/> = 56 &lt;= 28 B, <see cref="TypeInputSystems"/> = 57 = 10 B),
/// keeping <c>NetProtocol.cs</c> byte-identical at its 1,801-line baseline.
/// </summary>
public static class DamageExtNetProtocol
{
    public const byte TypeAirframeDamageExt = 56;
    public const byte TypeInputSystems = 57;

    public const int AirframeDamageExtHeaderSize = 4;
    public const int Section0Size = 5;
    public const int Section1Size = 6;
    public const int Section2Size = 6;
    public const int Section3Size = 3;
    public const int Section4Size = 4;
    public const int AirframeDamageExtMaxSize =
        AirframeDamageExtHeaderSize + Section0Size + Section1Size + Section2Size + Section3Size + Section4Size; // 28 B

    public const int InputSystemsSize = 10;

    /// <summary>ENet Channel 2 reliable for <see cref="NetProtocol.TypeAirframeDamage"/> (29, off Channel 0).</summary>
    public const int CoreDamageChannel = 2;

    /// <summary>ENet Channel 1 unreliable for <see cref="TypeAirframeDamageExt"/> (56, latest-wins).</summary>
    public const int ExtDamageChannel = 1;

    /// <summary>ENet Channel 1 unreliable for client -&gt; server <see cref="TypeInputSystems"/> (57).</summary>
    public const int SystemsInputChannel = 1;

    public const byte SectionJammedControls = 1 << 0;
    public const byte SectionWearAndLeaks = 1 << 1;
    public const byte SectionFireAndAgent = 1 << 2;
    public const byte SectionSparAndCabin = 1 << 3;
    public const byte SectionTanksCylsExt = 1 << 4;
    public const byte AllSectionsMask = 0x1F;

    public const double MaxEncodedTankLeakCm2 = 18.0;
    public const double MinEncodedSparTempC = 100.0;
    public const double MaxEncodedSparTempC = 450.0;

    public static int MeasureAirframeDamageExtSize(byte sectionMask)
    {
        int size = AirframeDamageExtHeaderSize;
        if ((sectionMask & SectionJammedControls) != 0) size += Section0Size;
        if ((sectionMask & SectionWearAndLeaks) != 0) size += Section1Size;
        if ((sectionMask & SectionFireAndAgent) != 0) size += Section2Size;
        if ((sectionMask & SectionSparAndCabin) != 0) size += Section3Size;
        if ((sectionMask & SectionTanksCylsExt) != 0) size += Section4Size;
        return size;
    }

    /// <summary>Zero-allocation encode of <see cref="TypeAirframeDamageExt"/> (&lt;= 28 B) into <paramref name="dest"/>.</summary>
    public static int EncodeAirframeDamageExt(in NetAirframeDamageExt frame, Span<byte> dest)
    {
        byte mask = (byte)(frame.SectionMask & AllSectionsMask);
        int required = MeasureAirframeDamageExtSize(mask);
        if (dest.Length < required)
        {
            throw new ArgumentException($"Destination span must be at least {required} bytes.", nameof(dest));
        }

        dest[0] = TypeAirframeDamageExt;
        dest[1] = frame.PlayerId;
        dest[2] = frame.RevisionLo;
        dest[3] = mask;
        int offset = AirframeDamageExtHeaderSize;

        if ((mask & SectionJammedControls) != 0)
        {
            ulong bits = 0UL;
            for (int i = 0; i < NetAirframeDamageExt.MovableSurfaceCount; i++)
            {
                uint enc = (uint)(System.Math.Clamp((int)frame.GetJamQuantized(i), -15, 15) + 15);
                bits |= (ulong)(enc & 0x1Fu) << (i * 5);
            }
            bits |= (ulong)(frame.TrimAndCableFlags & 0x1Fu) << 35;
            for (int b = 0; b < Section0Size; b++)
            {
                dest[offset + b] = (byte)((bits >> (b * 8)) & 0xFFUL);
            }
            offset += Section0Size;
        }

        if ((mask & SectionWearAndLeaks) != 0)
        {
            dest[offset + 0] = frame.EngineWearLeak0;
            dest[offset + 1] = frame.EngineWearLeak1;
            dest[offset + 2] = frame.EngineWearLeak2;
            dest[offset + 3] = frame.EngineWearLeak3;
            dest[offset + 4] = (byte)((frame.TankLeakNibble0 & 0x0F) | ((frame.TankLeakNibble1 & 0x0F) << 4));
            dest[offset + 5] = (byte)((frame.TankLeakNibble2 & 0x0F) | ((frame.WindscreenOilNibble & 0x0F) << 4));
            offset += Section1Size;
        }

        if ((mask & SectionFireAndAgent) != 0)
        {
            ulong bits = 0UL;
            for (int s = 0; s < NetAirframeDamageExt.MaxFireSlots; s++)
            {
                bits |= (ulong)(frame.GetFireSlotPacked(s) & 0x3Fu) << (s * 6);
            }
            bits |= (ulong)(frame.ExtinguisherDischargingMask & 0x0Fu) << 42;
            bits |= (ulong)(frame.FireAlertFlags & 0x03u) << 46;
            for (int b = 0; b < Section2Size; b++)
            {
                dest[offset + b] = (byte)((bits >> (b * 8)) & 0xFFUL);
            }
            offset += Section2Size;
        }

        if ((mask & SectionSparAndCabin) != 0)
        {
            dest[offset + 0] = (byte)((frame.SparTempNibbleL & 0x0F) | ((frame.SparTempNibbleR & 0x0F) << 4));
            dest[offset + 1] = (byte)((frame.WingFatigueNibbleL & 0x0F) | ((frame.WingFatigueNibbleR & 0x0F) << 4));
            dest[offset + 2] = (byte)((frame.FlutterFatigueNibble & 0x0F) | ((frame.CockpitSmokeHeatNibble & 0x0F) << 4));
            offset += Section3Size;
        }

        if ((mask & SectionTanksCylsExt) != 0)
        {
            uint bits = 0u;
            bits |= (uint)(frame.TankFuelNibble0 & 0x0F);
            bits |= (uint)(frame.TankFuelNibble1 & 0x0F) << 4;
            bits |= (uint)(frame.TankFuelNibble2 & 0x0F) << 8;
            bits |= (uint)(frame.DeadCylinders0 & 0x07) << 12;
            bits |= (uint)(frame.DeadCylinders1 & 0x07) << 15;
            bits |= (uint)(frame.DeadCylinders2 & 0x07) << 18;
            bits |= (uint)(frame.DeadCylinders3 & 0x07) << 21;
            bits |= (uint)(frame.ExtinguisherCharges0 & 0x03) << 24;
            bits |= (uint)(frame.ExtinguisherCharges1 & 0x03) << 26;
            bits |= (uint)(frame.ExtinguisherCharges2 & 0x03) << 28;
            bits |= (uint)(frame.ExtinguisherCharges3 & 0x03) << 30;
            BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset, Section4Size), bits);
            offset += Section4Size;
        }

        return offset;
    }

    public static byte[] EncodeAirframeDamageExtToArray(in NetAirframeDamageExt frame)
    {
        int size = MeasureAirframeDamageExtSize((byte)(frame.SectionMask & AllSectionsMask));
        byte[] buffer = new byte[size];
        EncodeAirframeDamageExt(in frame, buffer);
        return buffer;
    }

    /// <summary>Zero-allocation decode of <see cref="TypeAirframeDamageExt"/> with strict length/mask validation.</summary>
    public static bool TryDecodeAirframeDamageExt(ReadOnlySpan<byte> source, out NetAirframeDamageExt frame)
    {
        frame = default;
        if (source.Length < AirframeDamageExtHeaderSize
            || source.Length > AirframeDamageExtMaxSize
            || source[0] != TypeAirframeDamageExt)
        {
            return false;
        }

        byte mask = source[3];
        if ((mask & ~AllSectionsMask) != 0)
        {
            return false;
        }

        int expectedLen = MeasureAirframeDamageExtSize(mask);
        if (source.Length != expectedLen)
        {
            return false;
        }

        frame.PlayerId = source[1];
        frame.RevisionLo = source[2];
        frame.SectionMask = mask;
        int offset = AirframeDamageExtHeaderSize;

        if ((mask & SectionJammedControls) != 0)
        {
            ulong bits = 0UL;
            for (int b = 0; b < Section0Size; b++)
            {
                bits |= (ulong)source[offset + b] << (b * 8);
            }
            for (int i = 0; i < NetAirframeDamageExt.MovableSurfaceCount; i++)
            {
                int raw = (int)((bits >> (i * 5)) & 0x1FUL);
                if (raw > 30) raw = 30;
                frame.SetJamQuantized(i, (sbyte)(raw - 15));
            }
            frame.TrimAndCableFlags = (byte)((bits >> 35) & 0x1FUL);
            offset += Section0Size;
        }

        if ((mask & SectionWearAndLeaks) != 0)
        {
            frame.EngineWearLeak0 = source[offset + 0];
            frame.EngineWearLeak1 = source[offset + 1];
            frame.EngineWearLeak2 = source[offset + 2];
            frame.EngineWearLeak3 = source[offset + 3];
            frame.TankLeakNibble0 = (byte)(source[offset + 4] & 0x0F);
            frame.TankLeakNibble1 = (byte)((source[offset + 4] >> 4) & 0x0F);
            frame.TankLeakNibble2 = (byte)(source[offset + 5] & 0x0F);
            frame.WindscreenOilNibble = (byte)((source[offset + 5] >> 4) & 0x0F);
            offset += Section1Size;
        }

        if ((mask & SectionFireAndAgent) != 0)
        {
            ulong bits = 0UL;
            for (int b = 0; b < Section2Size; b++)
            {
                bits |= (ulong)source[offset + b] << (b * 8);
            }
            for (int s = 0; s < NetAirframeDamageExt.MaxFireSlots; s++)
            {
                frame.SetFireSlotPacked(s, (byte)((bits >> (s * 6)) & 0x3FUL));
            }
            frame.ExtinguisherDischargingMask = (byte)((bits >> 42) & 0x0FUL);
            frame.FireAlertFlags = (byte)((bits >> 46) & 0x03UL);
            offset += Section2Size;
        }

        if ((mask & SectionSparAndCabin) != 0)
        {
            frame.SparTempNibbleL = (byte)(source[offset + 0] & 0x0F);
            frame.SparTempNibbleR = (byte)((source[offset + 0] >> 4) & 0x0F);
            frame.WingFatigueNibbleL = (byte)(source[offset + 1] & 0x0F);
            frame.WingFatigueNibbleR = (byte)((source[offset + 1] >> 4) & 0x0F);
            frame.FlutterFatigueNibble = (byte)(source[offset + 2] & 0x0F);
            frame.CockpitSmokeHeatNibble = (byte)((source[offset + 2] >> 4) & 0x0F);
            offset += Section3Size;
        }

        if ((mask & SectionTanksCylsExt) != 0)
        {
            uint bits = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(offset, Section4Size));
            frame.TankFuelNibble0 = (byte)(bits & 0x0Fu);
            frame.TankFuelNibble1 = (byte)((bits >> 4) & 0x0Fu);
            frame.TankFuelNibble2 = (byte)((bits >> 8) & 0x0Fu);
            frame.DeadCylinders0 = (byte)((bits >> 12) & 0x07u);
            frame.DeadCylinders1 = (byte)((bits >> 15) & 0x07u);
            frame.DeadCylinders2 = (byte)((bits >> 18) & 0x07u);
            frame.DeadCylinders3 = (byte)((bits >> 21) & 0x07u);
            frame.ExtinguisherCharges0 = (byte)((bits >> 24) & 0x03u);
            frame.ExtinguisherCharges1 = (byte)((bits >> 26) & 0x03u);
            frame.ExtinguisherCharges2 = (byte)((bits >> 28) & 0x03u);
            frame.ExtinguisherCharges3 = (byte)((bits >> 30) & 0x03u);
        }

        return true;
    }

    /// <summary>Zero-allocation encode of <see cref="TypeInputSystems"/> (exact 10 B) into <paramref name="dest"/>.</summary>
    public static int EncodeInputSystems(in SystemsInputFrame frame, Span<byte> dest)
    {
        if (dest.Length < InputSystemsSize)
        {
            throw new ArgumentException($"Destination span must be at least {InputSystemsSize} bytes.", nameof(dest));
        }

        byte sel = (byte)System.Math.Clamp((int)frame.FuelSelector, 0, (int)FuelSelectorMode.Crossfeed);
        bool cross = frame.Crossfeed || frame.FuelSelector == FuelSelectorMode.Crossfeed;
        dest[0] = TypeInputSystems;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(1, 4), frame.Sequence);
        dest[5] = (byte)((sel & 0x0F) | (cross ? 0x10 : 0) | ((frame.BoostPumpMask & 0x07) << 5));
        dest[6] = (byte)((frame.EngineFuelShutoffMask & 0x0F) | ((frame.EngineFeatherMask & 0x0F) << 4));
        dest[7] = (byte)(frame.EngineExtinguishMask & 0x0F);
        dest[8] = frame.Flags;
        dest[9] = ComputeCrc8(dest.Slice(0, 9));
        return InputSystemsSize;
    }

    public static byte[] EncodeInputSystemsToArray(in SystemsInputFrame frame)
    {
        byte[] buffer = new byte[InputSystemsSize];
        EncodeInputSystems(in frame, buffer);
        return buffer;
    }

    /// <summary>Zero-allocation decode of <see cref="TypeInputSystems"/> with CRC-8 and enum range checks.</summary>
    public static bool TryDecodeInputSystems(ReadOnlySpan<byte> source, out SystemsInputFrame frame)
    {
        frame = default;
        if (source.Length != InputSystemsSize || source[0] != TypeInputSystems)
        {
            return false;
        }

        if ((source[7] & 0xF0) != 0)
        {
            return false;
        }

        if (source[9] != ComputeCrc8(source.Slice(0, 9)))
        {
            return false;
        }

        byte selRaw = (byte)(source[5] & 0x0F);
        if (selRaw > (byte)FuelSelectorMode.Crossfeed)
        {
            return false;
        }

        uint sequence = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(1, 4));
        bool crossfeed = (source[5] & 0x10) != 0 || selRaw == (byte)FuelSelectorMode.Crossfeed;
        byte boostMask = (byte)((source[5] >> 5) & 0x07);
        byte shutoffMask = (byte)(source[6] & 0x0F);
        byte featherMask = (byte)((source[6] >> 4) & 0x0F);
        byte extMask = (byte)(source[7] & 0x0F);
        byte flags = source[8];

        frame = new SystemsInputFrame(
            Sequence: sequence,
            FuelSelector: (FuelSelectorMode)selRaw,
            Crossfeed: crossfeed,
            BoostPumpMask: boostMask,
            EngineFuelShutoffMask: shutoffMask,
            EngineFeatherMask: featherMask,
            EngineExtinguishMask: extMask,
            Flags: flags);
        return true;
    }

    public static byte ComputeCrc8(ReadOnlySpan<byte> data)
    {
        byte crc = 0x5A;
        for (int i = 0; i < data.Length; i++)
        {
            crc ^= data[i];
            for (int bit = 0; bit < 8; bit++)
            {
                crc = (crc & 0x80) != 0 ? (byte)((crc << 1) ^ 0x07) : (byte)(crc << 1);
            }
        }
        return crc;
    }

    public static sbyte QuantizeSigned5Bit(double normalized)
    {
        double v = double.IsFinite(normalized) ? DeterministicMath.Clamp(normalized, -1.0, 1.0) * 15.0 : 0.0;
        int q = v >= 0.0 ? (int)(v + 0.5) : -(int)(-v + 0.5);
        return (sbyte)System.Math.Clamp(q, -15, 15);
    }

    public static byte QuantizeNibble01(double value01)
    {
        if (!double.IsFinite(value01) || value01 <= 0.0) return 0;
        if (value01 >= 1.0) return 15;
        return (byte)System.Math.Clamp((int)(value01 * 15.0 + 0.5), 0, 15);
    }

    public static byte QuantizeCoolantLeakTier(double leakRatePerSec) =>
        leakRatePerSec <= 1e-6 ? (byte)0
        : leakRatePerSec <= 0.025 ? (byte)1
        : leakRatePerSec <= 0.075 ? (byte)2
        : (byte)3;

    public static double DequantizeCoolantLeakTier(byte tier) => tier switch
    {
        1 => 0.015,
        2 => 0.045,
        3 => 0.120,
        _ => 0.0,
    };

    public static byte QuantizeOilLeakTier(double leakRatePerSec) =>
        leakRatePerSec <= 1e-6 ? (byte)0
        : leakRatePerSec <= 0.020 ? (byte)1
        : leakRatePerSec <= 0.060 ? (byte)2
        : (byte)3;

    public static double DequantizeOilLeakTier(byte tier) => tier switch
    {
        1 => 0.012,
        2 => 0.038,
        3 => 0.100,
        _ => 0.0,
    };

    public static byte QuantizeTankLeakCm2(double areaCm2)
    {
        if (!double.IsFinite(areaCm2) || areaCm2 <= 1e-4) return 0;
        byte n = QuantizeNibble01(areaCm2 / MaxEncodedTankLeakCm2);
        return n == 0 ? (byte)1 : n;
    }

    public static double DequantizeTankLeakCm2(byte nibble) =>
        (nibble & 0x0F) / 15.0 * MaxEncodedTankLeakCm2;

    public static byte PackFireSlot(FireClass fireClass, double intensity)
    {
        if (!double.IsFinite(intensity) || intensity <= 0.05 || fireClass == FireClass.None)
        {
            return 0;
        }
        int intensityNibble = System.Math.Clamp((int)(DeterministicMath.Clamp(intensity, 0.0, 1.0) * 15.0 + 0.5), 1, 15);
        int class2Bit = System.Math.Clamp((int)fireClass - 1, 0, 3);
        return (byte)((class2Bit & 0x03) | ((intensityNibble & 0x0F) << 2));
    }

    public static byte QuantizeSparTempC(double tempC)
    {
        if (!double.IsFinite(tempC) || tempC <= MinEncodedSparTempC) return 0;
        double norm = (tempC - MinEncodedSparTempC) / (MaxEncodedSparTempC - MinEncodedSparTempC);
        byte n = QuantizeNibble01(norm);
        return n == 0 ? (byte)1 : n;
    }

    public static double DequantizeSparTempC(byte nibble)
    {
        int n = nibble & 0x0F;
        if (n == 0) return AirframeDamageState.DefaultAmbientTempC;
        return MinEncodedSparTempC + (n / 15.0) * (MaxEncodedSparTempC - MinEncodedSparTempC);
    }

    public static byte QuantizeCockpitTempAndSmoke(double cockpitTempC, bool smokeFailed)
    {
        double norm = double.IsFinite(cockpitTempC)
            ? DeterministicMath.Clamp((cockpitTempC - 35.0) / 175.0, 0.0, 1.0)
            : 0.0;
        byte n = QuantizeNibble01(norm);
        if (smokeFailed && n == 0)
        {
            n = 1;
        }
        return n;
    }

    public static double DequantizeCockpitTempC(byte nibble)
    {
        int n = nibble & 0x0F;
        if (n == 0) return AirframeDamageState.DefaultAmbientTempC;
        return 35.0 + (n / 15.0) * 175.0;
    }
}
