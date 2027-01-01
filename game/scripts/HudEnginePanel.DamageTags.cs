using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

public sealed partial class HudEnginePanel
{
    private const uint WingTailLossMask =
        (1u << (int)AirframePartId.WingInnerL) | (1u << (int)AirframePartId.WingOuterL)
        | (1u << (int)AirframePartId.WingInnerR) | (1u << (int)AirframePartId.WingOuterR)
        | (1u << (int)AirframePartId.TailplaneL) | (1u << (int)AirframePartId.TailplaneR)
        | (1u << (int)AirframePartId.Fin) | (1u << (int)AirframePartId.FuselageRear)
        | (1u << (int)AirframePartId.AileronL) | (1u << (int)AirframePartId.AileronR)
        | (1u << (int)AirframePartId.FlapL) | (1u << (int)AirframePartId.FlapR)
        | (1u << (int)AirframePartId.ElevatorL) | (1u << (int)AirframePartId.ElevatorR)
        | (1u << (int)AirframePartId.Rudder);

    private static readonly string[] FuelSelectorBadges =
    {
        "",           // FuelSelectorMode.All (default: clean header)
        "TANK MAIN",  // FuelSelectorMode.Main
        "TANK L",     // FuelSelectorMode.WingL
        "TANK R",     // FuelSelectorMode.WingR
        "TANK XFEED", // FuelSelectorMode.Crossfeed
    };

    private static readonly string[] EngineFaultLabels = { "ENG 1 FLT", "ENG 2 FLT", "ENG 3 FLT", "ENG 4 FLT" };
    private static readonly string[] EngineFailLabels = { "ENG 1 FAIL", "ENG 2 FAIL", "ENG 3 FAIL", "ENG 4 FAIL" };
    private static readonly string[] EngineFireLabels = { "ENG 1 FIRE", "ENG 2 FIRE", "ENG 3 FIRE", "ENG 4 FIRE" };

    private ulong _qDamageTagKey = ulong.MaxValue;
    private FuelSelectorMode _qFuelSelector = (FuelSelectorMode)byte.MaxValue;
    private string _fuelSelectorBadgeText = "";
    private int _qExtRem = int.MinValue;
    private int _qExtTotal = int.MinValue;
    private bool _qExtActive;
    private string _extBadgeText = "";
    private Color _extBadgeColor = new(0.36f, 0.80f, 0.98f);

    /// <summary>
    /// True when the aircraft has an active unlatched fire (driven by <see cref="AirframeDamageState.MaxFireIntensity"/>
    /// whenever airframe damage is active so extinguishing a fire turns the lamp off immediately).
    /// </summary>
    internal static bool HasUnlatchedActiveFire(AircraftSimulator sim)
    {
        AirframeDamageState af = sim.AirframeDamage;
        return af.IsIntact ? sim.Damage.Fire > 0.15 : af.MaxFireIntensity() > 0.05;
    }

    private bool SyncSystemsBadges(AircraftSimulator sim, in Controls controls)
    {
        bool dirty = false;
        AirframeDamageState af = sim.AirframeDamage;

        if (controls.FuelSelector != _qFuelSelector)
        {
            _qFuelSelector = controls.FuelSelector;
            int idx = (int)controls.FuelSelector;
            _fuelSelectorBadgeText = (uint)idx < (uint)FuelSelectorBadges.Length ? FuelSelectorBadges[idx] : "";
            dirty = true;
        }

        int extTotal = 0, extRem = 0;
        if (af.ExtinguisherType != ExtinguisherType.None && af.InitialExtinguisherCharges > 0)
        {
            int count = Math.Min(sim.EngineCount, AirframeDamageState.MaxEngines);
            extTotal = count * af.InitialExtinguisherCharges;
            for (int e = 0; e < count; e++)
            {
                extRem += af.EngineExtinguisherChargesAt(e);
            }
        }
        bool extActive = af.EngineExtinguisherActiveMask != 0;
        if (extRem != _qExtRem || extTotal != _qExtTotal || extActive != _qExtActive)
        {
            _qExtRem = extRem;
            _qExtTotal = extTotal;
            _qExtActive = extActive;
            if (extActive)
            {
                _extBadgeText = "EXT ACT";
                _extBadgeColor = _dropTankColor;
            }
            else if (extTotal > 0)
            {
                _sb.Clear();
                _sb.Append("EXT ");
                AppendFormatted(_sb, extRem, "0");
                _sb.Append('/');
                AppendFormatted(_sb, extTotal, "0");
                _extBadgeText = _sb.ToString();
                _extBadgeColor = extRem > 0 ? _dropTankColor : _mutedColor;
            }
            else
            {
                _extBadgeText = "";
                _extBadgeColor = _mutedColor;
            }
            dirty = true;
        }

        return dirty;
    }

    private static ulong ComputeDamageTagKey(AircraftSimulator sim, HudEngineGaugeModel model)
    {
        AirframeDamageState af = sim.AirframeDamage;
        ulong mask = 0UL;

        bool zoneFire = af.ZoneFire(0) > 0.05 || af.ZoneFire(1) > 0.05 || af.ZoneFire(2) > 0.05
            || (af.IsIntact && sim.Damage.Fire > 0.15);
        if (zoneFire) mask |= 1UL << 0;

        int engCount = Math.Min(sim.EngineCount, AirframeDamageState.MaxEngines);
        for (int e = 0; e < engCount; e++)
        {
            bool eFire = af.EngineFireIntensity(e) > 0.05;
            bool eCoolLoss = af.EngineCoolingTypeAt(e) == CoolingType.Liquid
                && (af.EngineCoolantAt(e) < 0.85 || af.EngineCoolantLeakRateAt(e) > 1e-5);
            bool eOilLoss = af.EngineOilAt(e) < 0.85 || af.EngineOilLeakRateAt(e) > 1e-5;
            bool eFail = sim.EngineFailedAt(e) || sim.EngineFlamedOutAt(e);
            bool eFault = eCoolLoss || eOilLoss
                || af.EngineIntegrityAt(e) < 0.80
                || sim.EngineThermalWearAt(e) > 0.25
                || (af.EngineControlsStuckMask & (1 << e)) != 0;

            if (eFire) mask |= 1UL << 1;
            if (eCoolLoss) mask |= 1UL << 4;
            if (eOilLoss) mask |= 1UL << 5;

            ulong engCode = eFire ? 3UL : eFail ? 2UL : eFault ? 1UL : 0UL;
            mask |= engCode << (24 + e * 2);
        }

        double activeLeak = af.IsIntact
            ? (sim.State.FuelKg > 0.0 ? sim.Damage.FuelLeakKgPerSecond : 0.0)
            : af.EffectiveFuelLeakKgPerSecond(sim.State.FuelKg);
        if (activeLeak > 0.0) mask |= 1UL << 2;
        if (sim.State.FuelKg <= 0.001) mask |= 1UL << 3;
        if (model.IsOverheating) mask |= 1UL << 6;

        EquipmentFailureFlags eq = af.EquipmentFailures;
        if ((eq & EquipmentFailureFlags.Electrical) != 0) mask |= 1UL << 7;
        if ((eq & EquipmentFailureFlags.Hydraulics) != 0) mask |= 1UL << 8;
        if ((eq & EquipmentFailureFlags.Instruments) != 0) mask |= 1UL << 9;
        if ((eq & EquipmentFailureFlags.Radio) != 0) mask |= 1UL << 10;
        if ((eq & (EquipmentFailureFlags.GunsLeft | EquipmentFailureFlags.GunsRight | EquipmentFailureFlags.GunsNose)) != 0) mask |= 1UL << 11;
        if ((eq & EquipmentFailureFlags.ControlCables) != 0) mask |= 1UL << 12;
        if ((eq & EquipmentFailureFlags.EngineControls) != 0 || af.EngineControlsStuckMask != 0) mask |= 1UL << 13;
        if ((eq & EquipmentFailureFlags.FuelTransfer) != 0) mask |= 1UL << 14;
        if ((af.DetachedMask & WingTailLossMask) != 0u) mask |= 1UL << 15;

        // Spec 0160 expanded tags: SMOKE, WOUNDED/PILOT CRIT/BLEEDING/PILOT KIA, FLUTTER, OVERSTRESS, EXT DISCH.
        if ((eq & EquipmentFailureFlags.CockpitSmoke) != 0 || af.CockpitTemperatureC >= 55.0) mask |= 1UL << 16;
        PilotHealthStatus pilotStatus = af.PilotStatus;
        if (pilotStatus == PilotHealthStatus.Incapacitated) mask |= 1UL << 18;
        else if (pilotStatus == PilotHealthStatus.SeverelyWounded) mask |= 1UL << 22;
        else if (pilotStatus == PilotHealthStatus.Wounded) mask |= 1UL << 17;
        if (af.IsPilotBleeding) mask |= 1UL << 23;
        if (af.FlutterFatigue > 0.02 || af.HasEvent(AirframeDamageEventFlags.FlutterOnset)) mask |= 1UL << 19;
        if (af.OverstressFraction > 0.35 || af.WingFatigue(0) > 0.15 || af.WingFatigue(1) > 0.15
            || af.HasEvent(AirframeDamageEventFlags.SparYieldCrack)) mask |= 1UL << 20;
        if (af.EngineExtinguisherActiveMask != 0) mask |= 1UL << 21;

        return mask;
    }

    private void FormatDamageTagStrip(ulong mask)
    {
        if (mask == 0UL) { _damageStripLine1 = ""; _damageStripLine2 = ""; return; }
        _sb.Clear();
        _sb2.Clear();
        float maxW = PanelWidth - 20.0f;
        float sepW = _font is not null ? _font.GetStringSize("  ", HorizontalAlignment.Left, -1, 9).X : 6.0f;
        float w1 = 0.0f;
        bool onLine2 = false;
        void AddLabel(string label)
        {
            float lw = _font is not null ? _font.GetStringSize(label, HorizontalAlignment.Left, -1, 9).X : label.Length * 5.6f;
            if (!onLine2)
            {
                if (_sb.Length > 0 && w1 + sepW + lw > maxW) onLine2 = true;
                else { if (_sb.Length > 0) { _sb.Append("  "); w1 += sepW; } _sb.Append(label); w1 += lw; return; }
            }
            if (_sb2.Length > 0) _sb2.Append("  ");
            _sb2.Append(label);
        }
        void Add(int bit, string label) { if ((mask & (1UL << bit)) != 0UL) AddLabel(label); }

        ulong fire = mask & 3UL;
        if (fire == 3UL) AddLabel("ENG/FUEL FIRE");
        else if (fire == 2UL) AddLabel("ENG FIRE");
        else if (fire == 1UL) AddLabel("FIRE");

        Add(21, "EXT DISCH");
        Add(16, "SMOKE");
        Add(18, "PILOT KIA");
        Add(22, "PILOT CRIT");
        Add(17, "WOUNDED");
        Add(23, "BLEEDING");
        Add(19, "FLUTTER");
        Add(20, "OVERSTRESS");

        for (int e = 0; e < AirframeDamageState.MaxEngines; e++)
        {
            int code = (int)((mask >> (24 + e * 2)) & 3UL);
            if (code == 3) AddLabel(EngineFireLabels[e]);
            else if (code == 2) AddLabel(EngineFailLabels[e]);
            else if (code == 1) AddLabel(EngineFaultLabels[e]);
        }

        Add(2, "FUEL LEAK"); Add(3, "FUEL EMPTY"); Add(5, "OIL LOSS"); Add(4, "COOLANT LOSS");
        Add(6, "OVERHEAT"); Add(15, "WING/TAIL LOSS"); Add(7, "ELEC FAIL"); Add(8, "HYD FAIL");
        Add(9, "INST FAIL"); Add(10, "RADIO OUT"); Add(11, "GUNS JAM"); Add(12, "CABLE DMG");
        Add(13, "ENG CONTROLS"); Add(14, "FUEL XFER");
        _damageStripLine1 = _sb.ToString();
        _damageStripLine2 = _sb2.ToString();
    }
}
