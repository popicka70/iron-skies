using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Cockpit instrument overlay: airspeed, artificial horizon, altimeter, engine cluster
/// and warning lamps. Kept for legacy interiors and available as a hero cockpit opt-in.
/// </summary>
public sealed partial class CockpitPanel : Control
{
    private Color _panelColor = new(0.02f, 0.03f, 0.035f, 0.65f);
    private Color _warnBarBgColor = new(0.04f, 0.05f, 0.06f, 0.92f);
    private Color _dialColor = new(0.04f, 0.05f, 0.055f, 0.92f);
    private Color _tickColor = new(0.75f, 0.80f, 0.72f);
    private Color _needleColor = new(0.98f, 0.85f, 0.35f);
    private Color _textColor = new(0.85f, 0.90f, 0.82f);
    private Color _warnColor = new(1.0f, 0.35f, 0.25f);
    private Color _horizonColor = new(0.35f, 0.75f, 0.45f);
    private ColorVisionMode _colorVisionMode = ColorVisionMode.Default;
    private bool _hudHighContrast;
    private bool _accessibilityInitialized;

    private AircraftSimulator? _sim;
    private Font _font = null!;
    private bool _hasValidSnapshot;
    private double _frozenSpeedMph;
    private double _frozenAltitudeFt;
    private double _frozenAltModFt;
    private double _frozenPitchDeg;
    private double _frozenRollDeg;
    private ulong _cachedWarnMask = ulong.MaxValue;
    private string _cachedWarnText = "";
    private readonly System.Text.StringBuilder _warnSb = new(128);
    private int _cachedExtKey = int.MinValue;
    private string _cachedExtText = "";
    private int _cachedTankMask = -1;
    private string _cachedTankText = "TANK ALL";

    private static readonly string[] EngFaultTags = { "ENG 1 FLT", "ENG 2 FLT", "ENG 3 FLT", "ENG 4 FLT" };
    private static readonly string[] EngFailTags = { "ENG 1 FAIL", "ENG 2 FAIL", "ENG 3 FAIL", "ENG 4 FAIL" };
    private static readonly string[] EngFireTags = { "ENG 1 FIRE", "ENG 2 FIRE", "ENG 3 FIRE", "ENG 4 FIRE" };
    private static readonly string[] TankIsolationLabels =
    {
        "TANK ALL", "TANK WINGS", "TANK M+R", "TANK R",
        "TANK M+L", "TANK L", "TANK MAIN", "TANK OFF",
    };

    public override void _Ready()
    {
        MouseFilter = MouseFilterEnum.Ignore;
        _font = ThemeDB.FallbackFont;
        Position = Vector2.Zero;
        Size = GetViewportRect().Size;
    }

    public void Bind(AircraftSimulator sim)
    {
        _sim = sim;
        _hasValidSnapshot = false;
        _cachedWarnMask = ulong.MaxValue;
        _cachedWarnText = "";
        _cachedExtKey = int.MinValue;
        _cachedExtText = "";
        _cachedTankMask = -1;
        _cachedTankText = "TANK ALL";
    }

    public void ApplyAccessibility(ColorVisionMode mode, bool highContrast)
    {
        if (_accessibilityInitialized && _colorVisionMode == mode && _hudHighContrast == highContrast)
        {
            return;
        }

        _accessibilityInitialized = true;
        _colorVisionMode = mode;
        _hudHighContrast = highContrast;
        AccessibilityPalette p = AccessibilityModel.PaletteFor(mode);
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.65, highContrast);
        _panelColor = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
        _warnBarBgColor = new Color(0.04f, 0.05f, 0.06f, highContrast ? 0.97f : 0.92f);
        _dialColor = new Color(0.03f, 0.04f, 0.05f, highContrast ? 0.98f : 0.92f);
        _tickColor = highContrast ? new Color(0.92f, 0.95f, 0.92f) : UiAccessibility.ToColor(p.TextMuted, 0.92f);
        _needleColor = UiAccessibility.ToColor(p.TargetReticle);
        _textColor = highContrast ? new Color(0.98f, 0.99f, 0.98f) : UiAccessibility.ToColor(p.TextPrimary);
        _warnColor = UiAccessibility.ToColor(p.Danger);
        _horizonColor = UiAccessibility.ToColor(p.Horizon);
    }

    public override void _Process(double delta)
    {
        Vector2 viewport = GetViewportRect().Size;
        if (Size != viewport)
        {
            Position = Vector2.Zero;
            Size = viewport;
        }

        if (Visible && _sim is not null)
        {
            QueueRedraw();
        }

    }

    public override void _Draw()
    {
        if (_sim is null)
        {
            return;
        }

        Vector2 size = GetViewportRect().Size;
        const float width = 820.0f;
        const float height = 212.0f;
        Vector2 origin = new((size.X - width) * 0.5f, size.Y - height - 18.0f);
        DrawRect(new Rect2(origin, new Vector2(width, height)), _panelColor);

        Godot.Basis basis = SimBridge.ToGodot(_sim.State.Orientation);
        Vector3 forward = -basis.Z;
        Vector3 right = basis.X;
        double pitchDeg = Math.Asin(Math.Clamp(forward.Y, -1.0f, 1.0f)) * 57.2957795;
        double rollDeg = Math.Atan2(-right.Y, basis.Y.Y) * 57.2957795;

        AirframeDamageState af = _sim.AirframeDamage;
        bool instFailed = af.IsEquipmentFailed(EquipmentFailureFlags.Instruments);
        double speedMph = _sim.Telemetry.SpeedMs * 2.23693629;
        double altitudeFt = _sim.State.AltitudeMeters * 3.2808399;
        double altModFt = (_sim.State.AltitudeMeters % 1000.0) * 3.2808399;

        if (instFailed)
        {
            if (!_hasValidSnapshot)
            {
                _hasValidSnapshot = true;
                _frozenSpeedMph = speedMph;
                _frozenAltitudeFt = altitudeFt;
                _frozenAltModFt = altModFt;
                _frozenPitchDeg = pitchDeg;
                _frozenRollDeg = rollDeg;
            }
            speedMph = _frozenSpeedMph;
            altitudeFt = _frozenAltitudeFt;
            altModFt = _frozenAltModFt;
            pitchDeg = _frozenPitchDeg;
            rollDeg = _frozenRollDeg;
        }
        else
        {
            _hasValidSnapshot = true;
            _frozenSpeedMph = speedMph;
            _frozenAltitudeFt = altitudeFt;
            _frozenAltModFt = altModFt;
            _frozenPitchDeg = pitchDeg;
            _frozenRollDeg = rollDeg;
        }

        DrawDial(origin + new Vector2(120, 96), 62, speedMph, 400, "MPH", 40, "AIRSPEED");
        DrawAttitude(origin + new Vector2(width * 0.5f, 96), 64, pitchDeg, rollDeg);
        DrawDial(origin + new Vector2(width - 92, 96), 62,
            altModFt, 1000, "FT", 100, "ALTITUDE");

        DrawString(_font, origin + new Vector2(220, 44),
            $"{altitudeFt,7:0} ft", HorizontalAlignment.Left, -1, 16, instFailed ? _warnColor : _textColor);
        DrawString(_font, origin + new Vector2(220, 66),
            $"{_sim.EngineRpm,5:0} RPM", HorizontalAlignment.Left, -1, 14, _textColor);
        DrawString(_font, origin + new Vector2(220, 84),
            $"{_sim.ManifoldPressureInHg,4:0.0} inHg", HorizontalAlignment.Left, -1, 14, _textColor);
        DrawString(_font, origin + new Vector2(220, 102),
            $"{_sim.CoolantC,4:0} C coolant", HorizontalAlignment.Left, -1, 14, _textColor);

        DrawString(_font, origin + new Vector2(width - 340, 44),
            $"{_sim.State.FuelKg,5:0} kg fuel", HorizontalAlignment.Left, -1, 14, _textColor);
        DrawString(_font, origin + new Vector2(width - 340, 62),
            $"{_sim.Weapons.TotalAmmo,4} rounds", HorizontalAlignment.Left, -1, 14, _textColor);
        DrawString(_font, origin + new Vector2(width - 340, 80),
            $"GEAR {(_sim.GearPosition > 0.95 ? "DOWN" : "UP")}", HorizontalAlignment.Left, -1, 14, _textColor);
        DrawString(_font, origin + new Vector2(width - 340, 98),
            $"FLAPS {_sim.FlapPosition * 100.0,3:0}%", HorizontalAlignment.Left, -1, 14, _textColor);

        int tankMask = (af.IsTankIsolated(0) ? 1 : 0) | (af.IsTankIsolated(1) ? 2 : 0) | (af.IsTankIsolated(2) ? 4 : 0);
        if (tankMask != _cachedTankMask)
        {
            _cachedTankMask = tankMask;
            _cachedTankText = TankIsolationLabels[tankMask];
        }
        DrawString(_font, origin + new Vector2(width - 340, 116),
            _cachedTankText, HorizontalAlignment.Left, -1, 12, tankMask != 0 ? _warnColor : _textColor);

        int extTotal = 0, extRem = 0;
        if (af.ExtinguisherType != ExtinguisherType.None && af.InitialExtinguisherCharges > 0)
        {
            int count = Math.Min(_sim.EngineCount, AirframeDamageState.MaxEngines);
            extTotal = count * af.InitialExtinguisherCharges;
            for (int e = 0; e < count; e++) extRem += af.EngineExtinguisherChargesAt(e);
        }
        bool extAct = af.EngineExtinguisherActiveMask != 0;
        int extKey = (extTotal << 8) | (extRem << 1) | (extAct ? 1 : 0);
        if (extKey != _cachedExtKey)
        {
            _cachedExtKey = extKey;
            _cachedExtText = extAct ? "EXT ACT" : (extTotal > 0 ? $"EXT {extRem}/{extTotal}" : "");
        }
        if (_cachedExtText.Length > 0)
        {
            DrawString(_font, origin + new Vector2(width - 340, 134),
                _cachedExtText, HorizontalAlignment.Left, -1, 12, extAct || extRem == 0 ? _warnColor : _textColor);
        }

        double stallAlpha = _sim.Definition.AlphaStallRad;
        if (!_sim.Telemetry.OnGround && _sim.Telemetry.AlphaRad > stallAlpha)
        {
            DrawString(_font, origin + new Vector2(width * 0.5f - 34, height - 14),
                "STALL", HorizontalAlignment.Left, -1, 18, _warnColor);
        }

        int rangeTotal = 0;
        int rangeAlive = 0;
        foreach (var target in _sim.Weapons.Targets)
        {
            if (!target.Static)
            {
                continue;
            }

            rangeTotal++;
            if (target.Alive)
            {
                rangeAlive++;
            }
        }

        DrawString(_font, origin + new Vector2(18, height - 12),
            $"{rangeAlive}/{rangeTotal} targets", HorizontalAlignment.Left, -1, 13, _textColor);

        ulong warnMask = BuildWarnMask(_sim, af);
        if (warnMask != _cachedWarnMask)
        {
            _cachedWarnMask = warnMask;
            _cachedWarnText = FormatWarnLine(warnMask);
        }
        if (_cachedWarnText.Length > 0)
        {
            DrawRect(new Rect2(origin.X, origin.Y - 22.0f, width, 20.0f), _warnBarBgColor);
            DrawRect(new Rect2(origin.X + 0.5f, origin.Y - 21.5f, width - 1.0f, 19.0f), _warnColor, filled: false, width: 1.0f);
            DrawString(_font, origin + new Vector2(10.0f, -8.0f), _cachedWarnText,
                HorizontalAlignment.Center, width - 20.0f, 11, _warnColor);
        }
    }

    private static ulong BuildWarnMask(AircraftSimulator sim, AirframeDamageState af)
    {
        ulong m = 0UL;
        EquipmentFailureFlags eq = af.EquipmentFailures;
        if ((eq & EquipmentFailureFlags.Instruments) != 0) m |= 1UL << 0;
        if ((eq & EquipmentFailureFlags.Electrical) != 0) m |= 1UL << 1;
        if ((eq & EquipmentFailureFlags.Hydraulics) != 0) m |= 1UL << 2;
        if ((eq & EquipmentFailureFlags.Radio) != 0) m |= 1UL << 3;
        if ((eq & (EquipmentFailureFlags.GunsLeft | EquipmentFailureFlags.GunsRight | EquipmentFailureFlags.GunsNose)) != 0) m |= 1UL << 4;
        if ((eq & EquipmentFailureFlags.ControlCables) != 0) m |= 1UL << 5;
        if ((eq & EquipmentFailureFlags.EngineControls) != 0 || af.EngineControlsStuckMask != 0) m |= 1UL << 6;
        if ((eq & EquipmentFailureFlags.FuelTransfer) != 0) m |= 1UL << 7;

        int engCount = Math.Min(sim.EngineCount, AirframeDamageState.MaxEngines);
        for (int e = 0; e < engCount; e++)
        {
            bool eFire = af.EngineFireIntensity(e) > 0.05;
            bool eFail = sim.EngineFailedAt(e) || sim.EngineFlamedOutAt(e);
            bool eFault = (af.EngineCoolingTypeAt(e) == CoolingType.Liquid && (af.EngineCoolantAt(e) < 0.85 || af.EngineCoolantLeakRateAt(e) > 1e-5))
                || af.EngineOilAt(e) < 0.85 || af.EngineOilLeakRateAt(e) > 1e-5
                || af.EngineIntegrityAt(e) < 0.80
                || sim.EngineThermalWearAt(e) > 0.25
                || (af.EngineControlsStuckMask & (1 << e)) != 0;
            if (eFire) m |= 1UL << 8;
            ulong engCode = eFire ? 3UL : eFail ? 2UL : eFault ? 1UL : 0UL;
            m |= engCode << (20 + e * 2);
        }

        // Unlatched fire warning driven by MaxFireIntensity() / zone fires (never stuck on legacy Damage.Fire).
        bool zoneFire = af.ZoneFire(0) > 0.05 || af.ZoneFire(1) > 0.05 || af.ZoneFire(2) > 0.05
            || (af.IsIntact && sim.Damage.Fire > 0.15);
        if (zoneFire) m |= 1UL << 9;

        double leak = af.IsIntact
            ? (sim.State.FuelKg > 0.0 ? sim.Damage.FuelLeakKgPerSecond : 0.0)
            : af.EffectiveFuelLeakKgPerSecond(sim.State.FuelKg);
        if (leak > 0.0) m |= 1UL << 10;
        if (sim.State.FuelKg <= 0.001) m |= 1UL << 11;

        if ((eq & EquipmentFailureFlags.CockpitSmoke) != 0 || af.CockpitTemperatureC >= 55.0) m |= 1UL << 12;
        PilotHealthStatus pilotStatus = af.PilotStatus;
        if (pilotStatus == PilotHealthStatus.Incapacitated) m |= 1UL << 14;
        else if (pilotStatus == PilotHealthStatus.SeverelyWounded) m |= 1UL << 18;
        else if (pilotStatus == PilotHealthStatus.Wounded) m |= 1UL << 13;
        if (af.IsPilotBleeding) m |= 1UL << 19;
        if (af.FlutterFatigue > 0.02 || af.HasEvent(AirframeDamageEventFlags.FlutterOnset)) m |= 1UL << 15;
        if (af.OverstressFraction > 0.35 || af.WingFatigue(0) > 0.15 || af.WingFatigue(1) > 0.15
            || af.HasEvent(AirframeDamageEventFlags.SparYieldCrack)) m |= 1UL << 16;
        if (af.EngineExtinguisherActiveMask != 0) m |= 1UL << 17;
        return m;
    }

    private string FormatWarnLine(ulong mask)
    {
        if (mask == 0UL) return "";
        _warnSb.Clear();
        void AddLabel(string label) { if (_warnSb.Length > 0) _warnSb.Append("   "); _warnSb.Append(label); }
        void Add(int bit, string label) { if ((mask & (1UL << bit)) != 0UL) AddLabel(label); }
        ulong fire = (mask >> 8) & 3UL;
        if (fire == 3UL) AddLabel("ENG/FUEL FIRE");
        else if (fire == 1UL) AddLabel("ENG FIRE");
        else if (fire == 2UL) AddLabel("FIRE");
        Add(17, "EXT DISCH"); Add(12, "SMOKE"); Add(14, "PILOT KIA"); Add(18, "PILOT CRIT"); Add(13, "WOUNDED"); Add(19, "BLEEDING");
        Add(15, "FLUTTER"); Add(16, "OVERSTRESS");
        for (int e = 0; e < AirframeDamageState.MaxEngines; e++)
        {
            int code = (int)((mask >> (20 + e * 2)) & 3UL);
            if (code == 3) AddLabel(EngFireTags[e]);
            else if (code == 2) AddLabel(EngFailTags[e]);
            else if (code == 1) AddLabel(EngFaultTags[e]);
        }
        Add(10, "FUEL LEAK"); Add(11, "FUEL EMPTY");
        Add(0, "INST FAIL"); Add(1, "ELEC FAIL"); Add(2, "HYD FAIL"); Add(3, "RADIO OUT");
        Add(4, "GUNS JAM"); Add(5, "CABLE DMG"); Add(6, "ENG CONTROLS"); Add(7, "FUEL XFER");
        return _warnSb.ToString();
    }

    private void DrawDial(
        Vector2 center, float radius, double value, double max, string unit,
        double tickStep, string label)
    {
        DrawCircle(center, radius, _dialColor);
        DrawArc(center, radius, 0.0f, Mathf.Tau, 48, _tickColor, 2.0f);

        const float startDegrees = -225.0f;
        const float sweepDegrees = 270.0f;
        int ticks = (int)Math.Round(max / tickStep);
        for (int i = 0; i <= ticks; i++)
        {
            float angle = Mathf.DegToRad(startDegrees + sweepDegrees * i / ticks);
            Vector2 dir = new(Mathf.Cos(angle), Mathf.Sin(angle));
            DrawLine(center + dir * (radius - 7), center + dir * radius, _tickColor, 1.5f);
        }

        double fraction = Math.Clamp(value / max, 0.0, 1.0);
        float needleAngle = Mathf.DegToRad(startDegrees + (float)(sweepDegrees * fraction));
        Vector2 needle = new(Mathf.Cos(needleAngle), Mathf.Sin(needleAngle));
        DrawLine(center - needle * 6, center + needle * (radius - 12), _needleColor, 3.0f);
        DrawCircle(center, 4.0f, _needleColor);

        DrawString(_font, center + new Vector2(-radius, radius + 16), label,
            HorizontalAlignment.Left, -1, 11, _textColor);
        DrawString(_font, center + new Vector2(-26, radius + 30), $"{value:0} {unit}",
            HorizontalAlignment.Left, -1, 12, _textColor);
    }

    private void DrawAttitude(Vector2 center, float radius, double pitchDeg, double rollDeg)
    {
        DrawCircle(center, radius, _dialColor);
        DrawArc(center, radius, 0.0f, Mathf.Tau, 48, _tickColor, 2.0f);

        float roll = Mathf.DegToRad((float)-rollDeg);
        Vector2 direction = new(Mathf.Cos(roll), Mathf.Sin(roll));
        Vector2 lift = new(-direction.Y, direction.X);
        float offset = Mathf.Clamp((float)pitchDeg * 1.6f, -radius * 0.8f, radius * 0.8f);
        Vector2 horizon = center + new Vector2(0, offset);

        DrawLine(horizon - direction * radius, horizon + direction * radius,
            _horizonColor, 2.0f);
        for (int p = -20; p <= 20; p += 10)
        {
            if (p == 0)
            {
                continue;
            }

            Vector2 mark = center + new Vector2(0, (float)p * 1.6f);
            float half = p % 20 == 0 ? 20.0f : 12.0f;
            DrawLine(mark - lift * half, mark + lift * half,
                new Color(_tickColor.R, _tickColor.G, _tickColor.B, 0.72f), 1.0f);
        }

        DrawLine(center - new Vector2(34, 0), center - new Vector2(10, 0), _needleColor, 3.0f);
        DrawLine(center + new Vector2(10, 0), center + new Vector2(34, 0), _needleColor, 3.0f);
        DrawCircle(center, 3.0f, _needleColor);
    }
}
