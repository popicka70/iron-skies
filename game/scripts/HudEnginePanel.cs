using System;
using System.Globalization;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Compact procedural Canvas2D engine &amp; management instrument cluster for the 2D HUD.
/// Displays throttle/WEP, RPM, boost/manifold (psi/inHg/ata) or jet EGT, coolant/oil
/// danger bands, supercharger stage (M/S), fuel &amp; drop-tank status, multi-engine health,
/// and radiator/prop/mixture/gear/flaps/trim controls with zero per-frame allocations.
/// </summary>
public sealed partial class HudEnginePanel : Control
{
    private const float PanelWidth = 348.0f;
    private const float SingleEngineHeight = 166.0f;
    private const float MultiEngineHeight = 204.0f;
    private const float MarginPx = 18.0f;

    private Color _bgColor = new(0.03f, 0.045f, 0.055f, 0.80f);
    private Color _warnStripBgColor = new(0.05f, 0.06f, 0.07f, 0.92f);
    private Color _cellBgColor = new(0.055f, 0.075f, 0.09f, 0.85f);
    private Color _borderColor = new(0.26f, 0.36f, 0.33f, 0.90f);
    private Color _dividerColor = new(0.20f, 0.28f, 0.26f, 0.65f);
    private Color _dialBgColor = new(0.025f, 0.035f, 0.042f, 0.94f);
    private Color _trackColor = new(0.16f, 0.21f, 0.20f, 0.85f);
    private Color _textColor = new(0.90f, 0.94f, 0.88f);
    private Color _mutedColor = new(0.62f, 0.70f, 0.66f);
    private Color _normalColor = new(0.32f, 0.86f, 0.48f);
    private Color _cautionColor = new(0.98f, 0.76f, 0.22f);
    private Color _dangerColor = new(0.98f, 0.28f, 0.24f);
    private Color _wepColor = new(1.00f, 0.44f, 0.14f);
    private Color _dropTankColor = new(0.36f, 0.80f, 0.98f);
    private Color _needleColor = new(0.98f, 0.88f, 0.42f);
    private string _cachedLanguage = string.Empty;
    private ColorVisionMode _colorVisionMode = ColorVisionMode.Default;
    private bool _hudHighContrast;
    private bool _accessibilityInitialized;

    private static readonly string[] PercentStrings = BuildPercentTable();
    private static readonly string[] EngineLabels = { "E1", "E2", "E3", "E4", "E5", "E6" };

    private struct EngineRowCache
    {
        public int QuantizedRpm;
        public string RpmText;
        public string LabelText;
        public string StatusText;
        public float RpmFraction;
        public GaugeBand RpmBand;
        public GaugeBand ThermalBand;
        public bool Abnormal;
    }

    private HudEngineGaugeModel? _model;
    private Font _font = null!;
    private readonly StringBuilder _sb = new(64);
    private readonly StringBuilder _sb2 = new(64);
    private EngineRowCache[] _engineRows = Array.Empty<EngineRowCache>();

    private bool _hasSnapshot;
    private string _headerText = "ENGINE";
    private string _rpmText = "0";
    private string _boostText = "0.0 psi";
    private string _manifoldSubText = "0\" / 0.0a";
    private string _egtDialText = "0°C";
    private string _throttleText = "0%";
    private string _coolantText = "0°C";
    private string _oilText = "0°C";
    private string _jetSpoolText = "0%";
    private string _fuelText = "100%";
    private string _radiatorText = "50%";
    private string _propText = "0%";
    private string _mixText = "85%";
    private string _flapsText = "0%";
    private string _gearText = "DN";
    private string _trimText = "E+0.00 A— R+0.00";
    private string _stageBadgeText = "M";
    private string _alertBadgeText = "";
    private Color _alertBadgeColor = new(0.32f, 0.86f, 0.48f);

    public HudEngineGaugeModel? GaugeModel => _model;

    private int _qThrottle = int.MinValue;
    private int _qRpm = int.MinValue;
    private int _qBoostTenths = int.MinValue;
    private int _qManifoldInt = int.MinValue;
    private int _qAtaTenths = int.MinValue;
    private int _qCoolant = int.MinValue;
    private int _qOil = int.MinValue;
    private int _qEgt = int.MinValue;
    private int _qJetSpool = int.MinValue;
    private int _qFuelPct = int.MinValue;
    private int _qFuelKg = int.MinValue;
    private int _qDropKg = int.MinValue;
    private bool _qDropFeeding;
    private bool _qLowFuel;
    private int _qRad = int.MinValue;
    private int _qProp = int.MinValue;
    private int _qMix = int.MinValue;
    private MixtureDisplayState _qMixState = (MixtureDisplayState)(-1);
    private bool _qMixPowerLoss;
    private int _qFlaps = int.MinValue;
    private GearIndicatorState _qGear = (GearIndicatorState)(-1);
    private int _qTrimE = int.MinValue;
    private int _qTrimA = int.MinValue;
    private int _qTrimR = int.MinValue;
    private SuperchargerStage _qStage = (SuperchargerStage)(-1);
    private SuperchargerMode _qScMode = (SuperchargerMode)(-1);
    private int _qAlertCode = int.MinValue;
    private int _qBandCode = int.MinValue;
    private int _qDamageTagMask = int.MinValue;
    private string _damageStripLine1 = "";
    private string _damageStripLine2 = "";

    private float _cachedScale = -1.0f;
    private Vector2 _cachedViewport = new(-1.0f, -1.0f);

    public override void _Ready()
    {
        MouseFilter = MouseFilterEnum.Ignore;
        _font = ThemeDB.FallbackFont;
        Size = new Vector2(PanelWidth, SingleEngineHeight);
    }

    public void Bind(AircraftDefinition definition)
    {
        ArgumentNullException.ThrowIfNull(definition);
        _model = new HudEngineGaugeModel(definition);
        int count = _model.EngineCount;
        float height = count > 1 ? MultiEngineHeight : SingleEngineHeight;
        Size = new Vector2(PanelWidth, height);

        bool anyJet = false;
        bool anyRocket = false;
        EngineDefinition[] units = definition.EngineUnits;
        for (int i = 0; i < units.Length; i++)
        {
            if (units[i].IsJet) anyJet = true;
            if (units[i].IsRocket) anyRocket = true;
        }

        _headerText = count switch
        {
            1 => anyRocket ? "ROCKET" : anyJet ? "TURBOJET" : "ENGINE",
            2 => anyRocket ? "ROCKETS ×2" : anyJet ? "TURBOJETS ×2" : "ENGINES ×2",
            3 => anyJet ? "TURBOJETS ×3" : "ENGINES ×3",
            _ => anyJet ? "TURBOJETS ×4" : "ENGINES ×4",
        };

        _engineRows = new EngineRowCache[count];
        for (int i = 0; i < count; i++)
        {
            _engineRows[i] = new EngineRowCache
            {
                QuantizedRpm = int.MinValue,
                RpmText = "0",
                LabelText = i < EngineLabels.Length ? EngineLabels[i] : "E",
                StatusText = "OK",
            };
        }

        ResetQuantizedCache();
        _cachedScale = -1.0f;
    }

    /// <summary>
    /// Updates the underlying engine-free model, refreshes screen placement for the
    /// current <paramref name="hudScale"/>, and queues a redraw only when quantized
    /// instrument values or accessibility settings actually change.
    /// </summary>
    public void SyncFrom(
        AircraftSimulator sim,
        in Controls controls,
        float hudScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode = ColorVisionMode.Default,
        bool hudHighContrast = false)
    {
        if (_model is null)
        {
            Bind(sim.Definition);
        }

        bool paletteDirty = ApplyAccessibility(colorVisionMode, hudHighContrast);
        HudEngineGaugeModel model = _model!;
        UpdatePlacement(hudScale, viewportSize);
        model.Update(sim, in controls);

        bool dirty = !_hasSnapshot || paletteDirty;

        int qThr = (int)Math.Round(model.ThrottlePercent);
        if (qThr != _qThrottle)
        {
            _qThrottle = qThr;
            _throttleText = model.IsWep
                ? FormatIntSuffix(qThr, "% WEP")
                : LookupPercent(qThr);
            dirty = true;
        }

        int qRpm = model.PrimaryMaxRpm <= 200.0
            ? (int)Math.Round(model.PrimaryRpm)
            : (int)Math.Round(model.PrimaryRpm / 10.0) * 10;
        if (qRpm != _qRpm)
        {
            _qRpm = qRpm;
            _rpmText = FormatInt(qRpm);
            dirty = true;
        }

        if (!model.HasJetEngines)
        {
            int qBoost = (int)Math.Round(model.PrimaryBoostPsi * 10.0);
            if (qBoost != _qBoostTenths)
            {
                _qBoostTenths = qBoost;
                _boostText = FormatSignedTenths(qBoost, " psi");
                dirty = true;
            }

            int qMap = (int)Math.Round(model.PrimaryManifoldInHg);
            int qAta = (int)Math.Round(model.PrimaryManifoldAta * 10.0);
            if (qMap != _qManifoldInt || qAta != _qAtaTenths)
            {
                _qManifoldInt = qMap;
                _qAtaTenths = qAta;
                _manifoldSubText = FormatManifoldSub(qMap, qAta);
                dirty = true;
            }

            int qClt = (int)Math.Round(model.MaxCoolantC);
            if (qClt != _qCoolant)
            {
                _qCoolant = qClt;
                _coolantText = FormatIntSuffix(qClt, "°C");
                dirty = true;
            }

            int qOil = (int)Math.Round(model.MaxOilC);
            if (qOil != _qOil)
            {
                _qOil = qOil;
                _oilText = FormatIntSuffix(qOil, "°C");
                dirty = true;
            }
        }
        else if (model.HasRocketEngines)
        {
            int qSpool = (int)Math.Round(model.PrimaryRpmFraction * 100.0);
            if (qSpool != _qEgt)
            {
                _qEgt = qSpool;
                _egtDialText = LookupPercent(qSpool);
                dirty = true;
            }
            if (qSpool != _qJetSpool)
            {
                _qJetSpool = qSpool;
                _jetSpoolText = model.FailedEngineCount > 0 ? "FAIL" : LookupPercent(qSpool);
                dirty = true;
            }
        }
        else
        {
            int qEgt = (int)Math.Round(model.MaxEgtC);
            if (qEgt != _qEgt)
            {
                _qEgt = qEgt;
                _egtDialText = FormatIntSuffix(qEgt, "°C");
                dirty = true;
            }

            int qSpool = (int)Math.Round(model.PrimaryRpmFraction * 100.0);
            if (qSpool != _qJetSpool)
            {
                _qJetSpool = qSpool;
                _jetSpoolText = model.FlamedOutEngineCount > 0 ? "FLM" : LookupPercent(qSpool);
                dirty = true;
            }
        }

        int qFuelPct = (int)Math.Round(model.FuelRemainingPercent);
        int qFuelKg = (int)Math.Round(model.MainFuelKg);
        int qDropKg = (int)Math.Round(model.DropTankFuelKg);
        if (qFuelPct != _qFuelPct || qFuelKg != _qFuelKg || qDropKg != _qDropKg
            || model.IsFeedingDropTank != _qDropFeeding || model.IsLowFuel != _qLowFuel)
        {
            _qFuelPct = qFuelPct;
            _qFuelKg = qFuelKg;
            _qDropKg = qDropKg;
            _qDropFeeding = model.IsFeedingDropTank;
            _qLowFuel = model.IsLowFuel;
            _fuelText = FormatFuelText(qFuelPct, qFuelKg, qDropKg, model.IsFeedingDropTank);
            dirty = true;
        }

        int qRad = (int)Math.Round(model.RadiatorPercent);
        if (qRad != _qRad)
        {
            _qRad = qRad;
            _radiatorText = LookupPercent(qRad);
            dirty = true;
        }

        int qProp = (int)Math.Round(model.PropPitchPercent);
        if (qProp != _qProp)
        {
            _qProp = qProp;
            _propText = model.HasJetEngines ? "—" : LookupPercent(qProp);
            dirty = true;
        }

        int qMix = (int)Math.Round(model.MixturePercent);
        if (qMix != _qMix
            || model.MixtureState != _qMixState
            || model.IsMixturePowerLoss != _qMixPowerLoss)
        {
            _qMix = qMix;
            _qMixState = model.MixtureState;
            _qMixPowerLoss = model.IsMixturePowerLoss;
            _mixText = model.MixtureState switch
            {
                MixtureDisplayState.Cutoff => "CUT",
                MixtureDisplayState.AutoRich => "AUTO R",
                MixtureDisplayState.AutoLean => "AUTO L",
                MixtureDisplayState.AutoOverLean => "LEAN!",
                MixtureDisplayState.ManualRich => model.IsMixturePowerLoss ? "RICH!" : LookupPercent(qMix),
                MixtureDisplayState.ManualLean => model.IsMixturePowerLoss ? "LEAN!" : LookupPercent(qMix),
                _ => model.HasJetEngines ? "—" : LookupPercent(qMix),
            };
            dirty = true;
        }

        int qFlaps = (int)Math.Round(model.FlapsPercent);
        if (qFlaps != _qFlaps)
        {
            _qFlaps = qFlaps;
            _flapsText = LookupPercent(qFlaps);
            dirty = true;
        }

        if (model.GearState != _qGear)
        {
            _qGear = model.GearState;
            _gearText = model.GearState switch
            {
                GearIndicatorState.Down => "DN",
                GearIndicatorState.Up => "UP",
                _ => "TR",
            };
            dirty = true;
        }

        int qTE = model.TrimElevatorFitted ? (int)Math.Round(model.TrimElevator * 100.0) : int.MinValue + 1;
        int qTA = model.TrimAileronFitted ? (int)Math.Round(model.TrimAileron * 100.0) : int.MinValue + 1;
        int qTR = model.TrimRudderFitted ? (int)Math.Round(model.TrimRudder * 100.0) : int.MinValue + 1;
        if (qTE != _qTrimE || qTA != _qTrimA || qTR != _qTrimR)
        {
            _qTrimE = qTE;
            _qTrimA = qTA;
            _qTrimR = qTR;
            _trimText = FormatTrimSummary(model);
            dirty = true;
        }

        if (model.SuperchargerStage != _qStage || model.SuperchargerMode != _qScMode)
        {
            _qStage = model.SuperchargerStage;
            _qScMode = model.SuperchargerMode;
            bool manualSc = model.SuperchargerMode != SuperchargerMode.Auto;
            _stageBadgeText = model.SuperchargerStage switch
            {
                SuperchargerStage.High => manualSc ? "S/C S*" : "S/C S",
                SuperchargerStage.Medium => manualSc ? "S/C M*" : "S/C M",
                _ => model.HasRocketEngines ? "RKT" : "JET",
            };
            dirty = true;
        }

        int alertCode = ComputeAlertCode(model);
        string activeLanguage = LocalizationService.CurrentLanguage;
        if (alertCode != _qAlertCode || !string.Equals(activeLanguage, _cachedLanguage, StringComparison.Ordinal))
        {
            _qAlertCode = alertCode;
            _cachedLanguage = activeLanguage;
            UpdateAlertBadge(model);
            dirty = true;
        }

        int bandCode = ((int)model.OverallBand)
            | ((int)model.PrimaryRpmBand << 2)
            | ((int)model.WorstCoolantBand << 4)
            | ((int)model.WorstOilBand << 6)
            | ((int)model.WorstEgtBand << 8)
            | ((int)model.FuelBand << 10)
            | (model.IsWep ? 1 << 12 : 0)
            | (model.IsBoostActive ? 1 << 13 : 0)
            | (model.HasEngineAsymmetry ? 1 << 14 : 0)
            | ((int)model.MixtureState << 15)
            | (model.IsMixturePowerLoss ? 1 << 18 : 0);
        if (bandCode != _qBandCode)
        {
            _qBandCode = bandCode;
            dirty = true;
        }

        int damageMask = ComputeDamageTagMask(sim, model);
        if (damageMask != _qDamageTagMask)
        {
            _qDamageTagMask = damageMask;
            FormatDamageTagStrip(damageMask);
            dirty = true;
        }

        if (model.EngineCount > 1)
        {
            for (int i = 0; i < model.EngineCount && i < _engineRows.Length; i++)
            {
                EngineGaugeState eng = model.GetEngine(i);
                int eRpm = (int)Math.Round(eng.Rpm / 10.0) * 10;
                bool abnormal = eng.Failed || eng.Feathered || eng.FlamedOut || eng.Windmilling;
                string status = eng.FlamedOut ? "FLM"
                    : eng.Feathered ? "FTHR"
                    : eng.Windmilling ? "WMIL"
                    : eng.Failed ? "FAIL"
                    : "OK";
                if (eRpm != _engineRows[i].QuantizedRpm
                    || _engineRows[i].StatusText != status
                    || _engineRows[i].RpmBand != eng.RpmBand
                    || _engineRows[i].ThermalBand != eng.ThermalBand)
                {
                    _engineRows[i].QuantizedRpm = eRpm;
                    _engineRows[i].RpmText = FormatInt(eRpm);
                    _engineRows[i].StatusText = status;
                    _engineRows[i].RpmFraction = (float)eng.RpmFraction;
                    _engineRows[i].RpmBand = eng.RpmBand;
                    _engineRows[i].ThermalBand = eng.ThermalBand;
                    _engineRows[i].Abnormal = abnormal;
                    dirty = true;
                }
            }
        }

        _hasSnapshot = true;
        if (dirty)
        {
            QueueRedraw();
        }
    }

    public bool ApplyAccessibility(ColorVisionMode mode, bool highContrast)
    {
        if (_accessibilityInitialized && _colorVisionMode == mode && _hudHighContrast == highContrast)
        {
            return false;
        }

        _accessibilityInitialized = true;
        _colorVisionMode = mode;
        _hudHighContrast = highContrast;

        AccessibilityPalette p = AccessibilityModel.PaletteFor(mode);
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.80, highContrast);
        float cellAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.85, highContrast);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.90, highContrast);

        _bgColor = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
        _warnStripBgColor = new Color(0.05f, 0.06f, 0.07f, highContrast ? 0.97f : 0.92f);
        _cellBgColor = highContrast
            ? new Color(0.025f, 0.035f, 0.045f, cellAlpha)
            : new Color(0.055f, 0.075f, 0.09f, cellAlpha);
        _borderColor = UiAccessibility.ToColor(p.PanelBorder, borderAlpha);
        _dividerColor = UiAccessibility.ToColor(p.PanelBorder, highContrast ? 0.88f : 0.65f);
        _dialBgColor = new Color(0.025f, 0.035f, 0.042f, highContrast ? 0.98f : 0.94f);
        _trackColor = new Color(0.16f, 0.21f, 0.20f, highContrast ? 0.95f : 0.85f);
        _textColor = highContrast ? new Color(0.98f, 0.99f, 0.98f) : UiAccessibility.ToColor(p.TextPrimary);
        _mutedColor = highContrast ? new Color(0.82f, 0.88f, 0.84f) : UiAccessibility.ToColor(p.TextMuted);
        _normalColor = UiAccessibility.ToColor(p.Friendly);
        _cautionColor = UiAccessibility.ToColor(p.Caution);
        _dangerColor = UiAccessibility.ToColor(p.Danger);
        _wepColor = mode == ColorVisionMode.Default
            ? new Color(1.00f, 0.44f, 0.14f)
            : UiAccessibility.ToColor(p.Hostile);
        _dropTankColor = UiAccessibility.ToColor(p.Accent);
        _needleColor = UiAccessibility.ToColor(p.TargetReticle);

        if (_model is not null)
        {
            UpdateAlertBadge(_model);
        }

        if (_hasSnapshot)
        {
            QueueRedraw();
        }

        return true;
    }

    public override void _Draw()
    {
        if (_model is null || !_hasSnapshot)
        {
            return;
        }

        HudEngineGaugeModel m = _model;
        float height = Size.Y;

        if (_damageStripLine1.Length > 0)
        {
            bool twoLines = _damageStripLine2.Length > 0;
            float stripH = twoLines ? 30.0f : 17.0f;
            float topY = -(stripH + 3.0f);
            DrawRect(new Rect2(0.0f, topY, PanelWidth, stripH), _warnStripBgColor);
            DrawRect(new Rect2(0.5f, topY + 0.5f, PanelWidth - 1.0f, stripH - 1.0f), _dangerColor, filled: false, width: 1.0f);
            DrawString(_font, new Vector2(6.0f, topY + 12.5f), _damageStripLine1,
                HorizontalAlignment.Left, PanelWidth - 12.0f, 9, _dangerColor);
            if (twoLines)
            {
                DrawString(_font, new Vector2(6.0f, topY + 25.5f), _damageStripLine2,
                    HorizontalAlignment.Left, PanelWidth - 12.0f, 9, _dangerColor);
            }
        }

        // Background card & perimeter border
        DrawRect(new Rect2(0.0f, 0.0f, PanelWidth, height), _bgColor);
        Color accent = m.HasAnyWarning ? _dangerColor : BandColor(m.OverallBand);
        DrawRect(new Rect2(0.0f, 0.0f, PanelWidth, 2.0f), accent);
        DrawRect(new Rect2(0.5f, 0.5f, PanelWidth - 1.0f, height - 1.0f), _borderColor, filled: false, width: 1.0f);

        // Header strip
        DrawString(_font, new Vector2(10.0f, 16.0f), _headerText,
            HorizontalAlignment.Left, -1, 11, _textColor);

        float rightCursor = PanelWidth - 8.0f;
        if (_alertBadgeText.Length > 0)
        {
            rightCursor -= DrawBadge(rightCursor, 4.0f, _alertBadgeText, _alertBadgeColor) + 5.0f;
        }

        Color stageColor = m.SuperchargerStage switch
        {
            SuperchargerStage.High => _cautionColor,
            SuperchargerStage.Medium => _normalColor,
            _ => _dropTankColor,
        };
        DrawBadge(rightCursor, 4.0f, _stageBadgeText, stageColor);

        DrawLine(new Vector2(8.0f, 22.0f), new Vector2(PanelWidth - 8.0f, 22.0f), _dividerColor, 1.0f);

        // Left Arc Gauge: RPM
        DrawArcDial(
            center: new Vector2(52.0f, 64.0f),
            radius: 29.0f,
            fraction: (float)Math.Clamp(m.PrimaryRpmFraction / 1.05, 0.0, 1.0),
            cautionStart: 0.95f / 1.05f,
            dangerStart: 1.00f / 1.05f,
            needleBand: m.PrimaryRpmBand,
            valueText: _rpmText,
            subText: m.HasRocketEngines ? "CHM%" : "RPM");

        // Middle Arc Gauge: Boost/Manifold (Piston), Chamber (Rocket), or EGT (Jet)
        if (!m.HasJetEngines)
        {
            DrawArcDial(
                center: new Vector2(130.0f, 64.0f),
                radius: 29.0f,
                fraction: (float)Math.Clamp(m.PrimaryManifoldFraction, 0.0, 1.0),
                cautionStart: 0.82f,
                dangerStart: 0.96f,
                needleBand: m.IsWep ? GaugeBand.Danger : m.IsBoostActive ? GaugeBand.Caution : GaugeBand.Normal,
                valueText: _boostText,
                subText: _manifoldSubText);
        }
        else if (m.HasRocketEngines)
        {
            float chmFrac = (float)Math.Clamp(m.PrimaryRpmFraction, 0.0, 1.0);
            DrawArcDial(
                center: new Vector2(130.0f, 64.0f),
                radius: 29.0f,
                fraction: chmFrac,
                cautionStart: 0.95f,
                dangerStart: 1.0f,
                needleBand: m.FailedEngineCount > 0 ? GaugeBand.Danger : m.PrimaryRpmBand,
                valueText: _egtDialText,
                subText: "THRUST");
        }
        else
        {
            float egtFrac = (float)Math.Clamp(m.MaxEgtC / 900.0, 0.0, 1.0);
            DrawArcDial(
                center: new Vector2(130.0f, 64.0f),
                radius: 29.0f,
                fraction: egtFrac,
                cautionStart: 675.0f / 900.0f,
                dangerStart: 750.0f / 900.0f,
                needleBand: m.WorstEgtBand,
                valueText: _egtDialText,
                subText: "EGT");
        }

        // Right-side compact bar gauges
        float barRowX = 176.0f;
        float barX = 208.0f;
        float barW = 68.0f;
        float valX = 281.0f;

        // 1. Throttle / WEP
        float thrFrac = (float)Math.Clamp(m.ThrottleFraction, 0.0, 1.0);
        Color thrColor = m.IsWep ? _wepColor : m.IsBoostActive ? _cautionColor : _normalColor;
        DrawBarRow(barRowX, 34.0f, barX, barW, valX, "THR", thrFrac,
            m.IsWep ? (float)Math.Clamp((m.ThrottleFraction - 1.0) / 0.2, 0.0, 1.0) : 0.0f,
            thrColor, _throttleText, _textColor);

        if (!m.HasJetEngines)
        {
            // 2. Coolant
            float cltFrac = m.CoolantMaxLimitC > 0.0
                ? (float)Math.Clamp(m.MaxCoolantC / (m.CoolantMaxLimitC * 1.15), 0.0, 1.0)
                : 0.0f;
            Color cltColor = BandColor(m.WorstCoolantBand);
            DrawBarRow(barRowX, 55.0f, barX, barW, valX, "CLT", cltFrac, 0.0f,
                cltColor, _coolantText, m.WorstCoolantBand == GaugeBand.Normal ? _textColor : cltColor);

            // 3. Oil
            float oilFrac = m.OilMaxLimitC > 0.0
                ? (float)Math.Clamp(m.MaxOilC / (m.OilMaxLimitC * 1.15), 0.0, 1.0)
                : 0.0f;
            Color oilColor = BandColor(m.WorstOilBand);
            DrawBarRow(barRowX, 76.0f, barX, barW, valX, "OIL", oilFrac, 0.0f,
                oilColor, _oilText, m.WorstOilBand == GaugeBand.Normal ? _textColor : oilColor);
        }
        else if (m.HasRocketEngines)
        {
            // 2. Chamber thrust %
            float chmFrac = (float)Math.Clamp(m.PrimaryRpmFraction, 0.0, 1.0);
            Color chmColor = m.FailedEngineCount > 0 ? _dangerColor : BandColor(m.PrimaryRpmBand);
            DrawBarRow(barRowX, 55.0f, barX, barW, valX, "CHM", chmFrac, 0.0f,
                chmColor, _egtDialText, m.FailedEngineCount > 0 ? _dangerColor : _textColor);

            // 3. Turbopump state
            DrawBarRow(barRowX, 76.0f, barX, barW, valX, "PMP", chmFrac, 0.0f,
                chmColor, _jetSpoolText, m.FailedEngineCount > 0 ? _dangerColor : _textColor);
        }
        else
        {
            // 2. EGT bar
            float egtFrac = (float)Math.Clamp(m.MaxEgtC / 900.0, 0.0, 1.0);
            Color egtColor = BandColor(m.WorstEgtBand);
            DrawBarRow(barRowX, 55.0f, barX, barW, valX, "EGT", egtFrac, 0.0f,
                egtColor, _egtDialText, m.WorstEgtBand == GaugeBand.Normal ? _textColor : egtColor);

            // 3. Spool %
            Color splColor = m.FlamedOutEngineCount > 0 ? _dangerColor : BandColor(m.PrimaryRpmBand);
            DrawBarRow(barRowX, 76.0f, barX, barW, valX, "SPL",
                (float)Math.Clamp(m.PrimaryRpmFraction, 0.0, 1.0), 0.0f,
                splColor, _jetSpoolText, m.FlamedOutEngineCount > 0 ? _dangerColor : _textColor);
        }

        // 4. Fuel + Drop tank
        Color fuelBarColor = m.IsFeedingDropTank ? _dropTankColor : BandColor(m.FuelBand);
        Color fuelValColor = m.IsLowFuel ? _dangerColor : m.IsFeedingDropTank ? _dropTankColor : _textColor;
        DrawBarRow(barRowX, 97.0f, barX, barW, valX,
            m.IsFeedingDropTank ? "DRP" : "FUEL",
            (float)Math.Clamp(m.FuelRemainingFraction, 0.0, 1.0), 0.0f,
            fuelBarColor, _fuelText, fuelValColor);

        float nextY = 114.0f;

        // Multi-engine strip (2..4 engines)
        if (m.EngineCount > 1)
        {
            DrawLine(new Vector2(8.0f, nextY), new Vector2(PanelWidth - 8.0f, nextY), _dividerColor, 1.0f);
            float stripTop = nextY + 4.0f;
            float stripHeight = 30.0f;
            int n = _engineRows.Length;
            float gap = 5.0f;
            float cellW = (PanelWidth - 16.0f - gap * (n - 1)) / n;

            for (int i = 0; i < n; i++)
            {
                ref readonly EngineRowCache row = ref _engineRows[i];
                float cx = 8.0f + i * (cellW + gap);
                DrawRect(new Rect2(cx, stripTop, cellW, stripHeight), _cellBgColor);

                GaugeBand cellBand = row.Abnormal ? GaugeBand.Danger
                    : (int)row.ThermalBand >= (int)row.RpmBand ? row.ThermalBand : row.RpmBand;
                Color cellBorder = cellBand == GaugeBand.Normal ? _dividerColor : BandColor(cellBand);
                DrawRect(new Rect2(cx + 0.5f, stripTop + 0.5f, cellW - 1.0f, stripHeight - 1.0f),
                    cellBorder, filled: false, width: 1.0f);

                DrawString(_font, new Vector2(cx + 4.0f, stripTop + 11.0f), row.LabelText,
                    HorizontalAlignment.Left, -1, 10, _mutedColor);

                Color statusColor = row.Abnormal ? _dangerColor : BandColor(row.ThermalBand);
                if (row.Abnormal)
                {
                    DrawString(_font, new Vector2(cx + 24.0f, stripTop + 11.0f), row.StatusText,
                        HorizontalAlignment.Left, -1, 9, _dangerColor);
                }
                else
                {
                    DrawCircle(new Vector2(cx + cellW - 7.0f, stripTop + 7.5f), 3.0f, statusColor);
                }

                // Mini RPM bar & readout
                float miniBarW = cellW - 8.0f;
                float miniBarY = stripTop + 15.0f;
                DrawRect(new Rect2(cx + 4.0f, miniBarY, miniBarW, 4.0f), _trackColor);
                float fillW = miniBarW * Math.Clamp(row.RpmFraction, 0.0f, 1.0f);
                if (fillW > 0.5f)
                {
                    DrawRect(new Rect2(cx + 4.0f, miniBarY, fillW, 4.0f), BandColor(row.RpmBand));
                }

                DrawString(_font, new Vector2(cx + 4.0f, stripTop + 28.0f), row.RpmText,
                    HorizontalAlignment.Left, -1, 10, row.Abnormal ? _dangerColor : _textColor);
            }

            nextY += 38.0f;
        }

        // Bottom Controls & Airframe Summary
        DrawLine(new Vector2(8.0f, nextY), new Vector2(PanelWidth - 8.0f, nextY), _dividerColor, 1.0f);

        float ctrlY = nextY + 17.0f;
        DrawMiniControlBar(10.0f, ctrlY, "RAD", (float)(m.RadiatorPercent * 0.01), _radiatorText, _normalColor);
        DrawMiniControlBar(122.0f, ctrlY, "PROP", (float)(m.PropPitchPercent * 0.01), _propText,
            m.HasJetEngines ? _mutedColor : _dropTankColor);
        Color mixBarColor = m.MixtureState switch
        {
            MixtureDisplayState.Cutoff => _dangerColor,
            MixtureDisplayState.AutoRich => _normalColor,
            MixtureDisplayState.AutoLean => _dropTankColor,
            MixtureDisplayState.AutoOverLean => _dangerColor,
            MixtureDisplayState.ManualOptimal => _normalColor,
            MixtureDisplayState.ManualLean => m.IsMixturePowerLoss ? _dangerColor : _dropTankColor,
            MixtureDisplayState.ManualRich => m.IsMixturePowerLoss ? _cautionColor : _normalColor,
            _ => m.HasJetEngines ? _mutedColor : _cautionColor,
        };
        DrawMiniControlBar(234.0f, ctrlY, "MIX", (float)(m.MixturePercent * 0.01), _mixText, mixBarColor);

        float airY = nextY + 37.0f;
        DrawString(_font, new Vector2(10.0f, airY), "GEAR", HorizontalAlignment.Left, -1, 10, _mutedColor);
        Color gearColor = m.GearState switch
        {
            GearIndicatorState.Down => _normalColor,
            GearIndicatorState.Transit => _cautionColor,
            _ => _mutedColor,
        };
        DrawString(_font, new Vector2(40.0f, airY), _gearText, HorizontalAlignment.Left, -1, 11, gearColor);

        DrawString(_font, new Vector2(72.0f, airY), "FLAP", HorizontalAlignment.Left, -1, 10, _mutedColor);
        Color flapColor = m.FlapsPercent > 1.0 ? _dropTankColor : _mutedColor;
        DrawString(_font, new Vector2(102.0f, airY), _flapsText, HorizontalAlignment.Left, -1, 11, flapColor);

        DrawString(_font, new Vector2(144.0f, airY), "TRIM", HorizontalAlignment.Left, -1, 10, _mutedColor);
        DrawString(_font, new Vector2(174.0f, airY), _trimText, HorizontalAlignment.Left, -1, 11, _textColor);
    }

    private void DrawArcDial(
        Vector2 center,
        float radius,
        float fraction,
        float cautionStart,
        float dangerStart,
        GaugeBand needleBand,
        string valueText,
        string subText)
    {
        const float startDeg = 150.0f;
        const float sweepDeg = 240.0f;
        float startRad = Mathf.DegToRad(startDeg);
        float endRad = Mathf.DegToRad(startDeg + sweepDeg);

        DrawCircle(center, radius, _dialBgColor);
        DrawArc(center, radius - 2.0f, startRad, endRad, 28, _trackColor, 3.5f, true);

        float cautionRad = Mathf.DegToRad(startDeg + sweepDeg * cautionStart);
        float dangerRad = Mathf.DegToRad(startDeg + sweepDeg * dangerStart);
        DrawArc(center, radius - 2.0f, startRad, cautionRad, 18, _normalColor, 3.0f, true);
        DrawArc(center, radius - 2.0f, cautionRad, dangerRad, 8, _cautionColor, 3.0f, true);
        DrawArc(center, radius - 2.0f, dangerRad, endRad, 6, _dangerColor, 3.5f, true);

        for (int i = 0; i <= 6; i++)
        {
            float angle = Mathf.DegToRad(startDeg + sweepDeg * i / 6.0f);
            Vector2 dir = new(Mathf.Cos(angle), Mathf.Sin(angle));
            DrawLine(center + dir * (radius - 7.5f), center + dir * (radius - 3.5f), _mutedColor, 1.2f, true);
        }

        float needleAngle = Mathf.DegToRad(startDeg + sweepDeg * Math.Clamp(fraction, 0.0f, 1.0f));
        Vector2 needleDir = new(Mathf.Cos(needleAngle), Mathf.Sin(needleAngle));
        Color nColor = needleBand == GaugeBand.Normal ? _needleColor : BandColor(needleBand);
        DrawLine(center - needleDir * 4.0f, center + needleDir * (radius - 7.0f), nColor, 2.2f, true);
        DrawCircle(center, 3.0f, nColor);

        const float halfTextW = 38.0f;
        DrawString(_font, center + new Vector2(-halfTextW, 21.0f), valueText,
            HorizontalAlignment.Center, halfTextW * 2.0f, 10, nColor);
        DrawString(_font, center + new Vector2(-halfTextW, 33.0f), subText,
            HorizontalAlignment.Center, halfTextW * 2.0f, 9, _mutedColor);
    }

    private void DrawBarRow(
        float labelX,
        float baselineY,
        float barX,
        float barW,
        float valX,
        string label,
        float fraction,
        float wepExtraFraction,
        Color barColor,
        string valueText,
        Color valueColor)
    {
        DrawString(_font, new Vector2(labelX, baselineY), label,
            HorizontalAlignment.Left, -1, 10, _mutedColor);

        float barY = baselineY - 8.0f;
        DrawRect(new Rect2(barX, barY, barW, 8.0f), _trackColor);
        float fill = barW * Math.Clamp(fraction, 0.0f, 1.0f);
        if (fill > 0.5f)
        {
            DrawRect(new Rect2(barX, barY, fill, 8.0f), barColor);
        }

        if (wepExtraFraction > 0.0f)
        {
            float wepW = Math.Max(4.0f, 10.0f * Math.Clamp(wepExtraFraction, 0.0f, 1.0f));
            DrawRect(new Rect2(barX + barW - wepW, barY - 1.0f, wepW, 10.0f), _wepColor);
        }

        DrawString(_font, new Vector2(valX, baselineY), valueText,
            HorizontalAlignment.Left, -1, 10, valueColor);
    }

    private void DrawMiniControlBar(
        float x, float baselineY, string label, float fraction, string valueText, Color barColor)
    {
        DrawString(_font, new Vector2(x, baselineY), label, HorizontalAlignment.Left, -1, 10, _mutedColor);
        float barX = x + 34.0f;
        float barY = baselineY - 7.0f;
        const float barW = 32.0f;
        DrawRect(new Rect2(barX, barY, barW, 6.0f), _trackColor);
        float fill = barW * Math.Clamp(fraction, 0.0f, 1.0f);
        if (fill > 0.5f)
        {
            DrawRect(new Rect2(barX, barY, fill, 6.0f), barColor);
        }

        DrawString(_font, new Vector2(barX + barW + 4.0f, baselineY), valueText,
            HorizontalAlignment.Left, -1, 10, _textColor);
    }

    private float DrawBadge(float rightEdgeX, float topY, string text, Color color)
    {
        float width = Math.Max(28.0f, text.Length * 6.5f + 10.0f);
        float x = rightEdgeX - width;
        DrawRect(new Rect2(x, topY, width, 14.0f), new Color(color.R, color.G, color.B, _hudHighContrast ? 0.28f : 0.18f));
        DrawRect(new Rect2(x + 0.5f, topY + 0.5f, width - 1.0f, 13.0f), color, filled: false, width: 1.0f);
        DrawString(_font, new Vector2(x, topY + 11.0f), text,
            HorizontalAlignment.Center, width, 9, color);
        return width;
    }

    private void UpdatePlacement(float hudScale, Vector2 viewportSize)
    {
        float s = Mathf.Clamp(hudScale, 0.8f, 1.6f);
        if (Mathf.Abs(s - _cachedScale) < 0.001f && _cachedViewport == viewportSize)
        {
            return;
        }

        _cachedScale = s;
        _cachedViewport = viewportSize;
        Scale = new Vector2(s, s);
        Position = new Vector2(
            Mathf.Max(MarginPx, viewportSize.X - Size.X * s - MarginPx),
            Mathf.Max(MarginPx, viewportSize.Y - Size.Y * s - MarginPx));
    }

    private void UpdateAlertBadge(HudEngineGaugeModel m)
    {
        if (m.FlamedOutEngineCount > 0)
        {
            _alertBadgeText = LocalizationService.Tr("hud.alert.flameout");
            _alertBadgeColor = _dangerColor;
        }
        else if (m.FailedEngineCount > 0)
        {
            _alertBadgeText = LocalizationService.Tr("hud.alert.eng_fail");
            _alertBadgeColor = _dangerColor;
        }
        else if (m.IsOverheating)
        {
            _alertBadgeText = LocalizationService.Tr("hud.alert.overheat");
            _alertBadgeColor = _dangerColor;
        }
        else if (m.IsLowFuel)
        {
            _alertBadgeText = LocalizationService.Tr("hud.alert.low_fuel");
            _alertBadgeColor = _dangerColor;
        }
        else if (m.IsWep)
        {
            _alertBadgeText = LocalizationService.Tr("hud.alert.wep");
            _alertBadgeColor = _wepColor;
        }
        else if (m.IsBoostActive)
        {
            _alertBadgeText = LocalizationService.Tr("hud.alert.boost");
            _alertBadgeColor = _cautionColor;
        }
        else if (m.IsFeedingDropTank)
        {
            _alertBadgeText = LocalizationService.Tr("hud.alert.drop");
            _alertBadgeColor = _dropTankColor;
        }
        else if (m.HasEngineAsymmetry)
        {
            _alertBadgeText = LocalizationService.Tr("hud.alert.asym");
            _alertBadgeColor = _cautionColor;
        }
        else if (m.IsMixturePowerLoss)
        {
            _alertBadgeText = m.MixtureState == MixtureDisplayState.ManualRich
                ? LocalizationService.Tr("hud.alert.mix_rich")
                : LocalizationService.Tr("hud.alert.mix_lean");
            _alertBadgeColor = _cautionColor;
        }
        else
        {
            _alertBadgeText = "";
            _alertBadgeColor = _normalColor;
        }
    }

    private static int ComputeAlertCode(HudEngineGaugeModel m) =>
        m.FlamedOutEngineCount > 0 ? 1
        : m.FailedEngineCount > 0 ? 2
        : m.IsOverheating ? 3
        : m.IsLowFuel ? 4
        : m.IsWep ? 5
        : m.IsBoostActive ? 6
        : m.IsFeedingDropTank ? 7
        : m.HasEngineAsymmetry ? 8
        : m.IsMixturePowerLoss
            ? (m.MixtureState == MixtureDisplayState.ManualRich ? 9 : 10)
        : 0;

    private Color BandColor(GaugeBand band) => band switch
    {
        GaugeBand.Danger => _dangerColor,
        GaugeBand.Caution => _cautionColor,
        _ => _normalColor,
    };

    private void ResetQuantizedCache()
    {
        _hasSnapshot = false;
        _qThrottle = int.MinValue;
        _qRpm = int.MinValue;
        _qBoostTenths = int.MinValue;
        _qManifoldInt = int.MinValue;
        _qAtaTenths = int.MinValue;
        _qCoolant = int.MinValue;
        _qOil = int.MinValue;
        _qEgt = int.MinValue;
        _qJetSpool = int.MinValue;
        _qFuelPct = int.MinValue;
        _qFuelKg = int.MinValue;
        _qDropKg = int.MinValue;
        _qRad = int.MinValue;
        _qProp = int.MinValue;
        _qMix = int.MinValue;
        _qMixState = (MixtureDisplayState)(-1);
        _qMixPowerLoss = false;
        _qFlaps = int.MinValue;
        _qGear = (GearIndicatorState)(-1);
        _qTrimE = int.MinValue;
        _qTrimA = int.MinValue;
        _qTrimR = int.MinValue;
        _qStage = (SuperchargerStage)(-1);
        _qScMode = (SuperchargerMode)(-1);
        _qAlertCode = int.MinValue;
        _qBandCode = int.MinValue;
        _qDamageTagMask = int.MinValue;
        _damageStripLine1 = "";
        _damageStripLine2 = "";
    }

    private const uint WingTailLossMask =
        (1u << (int)AirframePartId.WingInnerL) | (1u << (int)AirframePartId.WingOuterL)
        | (1u << (int)AirframePartId.WingInnerR) | (1u << (int)AirframePartId.WingOuterR)
        | (1u << (int)AirframePartId.TailplaneL) | (1u << (int)AirframePartId.TailplaneR)
        | (1u << (int)AirframePartId.Fin) | (1u << (int)AirframePartId.FuselageRear)
        | (1u << (int)AirframePartId.AileronL) | (1u << (int)AirframePartId.AileronR)
        | (1u << (int)AirframePartId.FlapL) | (1u << (int)AirframePartId.FlapR)
        | (1u << (int)AirframePartId.ElevatorL) | (1u << (int)AirframePartId.ElevatorR)
        | (1u << (int)AirframePartId.Rudder);

    private static int ComputeDamageTagMask(AircraftSimulator sim, HudEngineGaugeModel model)
    {
        AirframeDamageState af = sim.AirframeDamage;
        int mask = 0;
        if (af.ZoneFire(0) > 0.05 || af.ZoneFire(1) > 0.05 || af.ZoneFire(2) > 0.05 || sim.Damage.Fire > 0.15) mask |= 1 << 0;
        for (int e = 0; e < sim.EngineCount; e++)
        {
            if (af.EngineFireIntensity(e) > 0.05) mask |= 1 << 1;
            if (af.EngineCoolantAt(e) < 0.85) mask |= 1 << 4;
            if (af.EngineOilAt(e) < 0.85) mask |= 1 << 5;
        }
        double activeLeak = af.IsIntact
            ? (sim.State.FuelKg > 0.0 ? sim.Damage.FuelLeakKgPerSecond : 0.0)
            : af.EffectiveFuelLeakKgPerSecond(sim.State.FuelKg);
        if (activeLeak > 0.0) mask |= 1 << 2;
        if (sim.State.FuelKg <= 0.001) mask |= 1 << 3;
        if (model.IsOverheating) mask |= 1 << 6;
        EquipmentFailureFlags eq = af.EquipmentFailures;
        if ((eq & EquipmentFailureFlags.Electrical) != 0) mask |= 1 << 7;
        if ((eq & EquipmentFailureFlags.Hydraulics) != 0) mask |= 1 << 8;
        if ((eq & EquipmentFailureFlags.Instruments) != 0) mask |= 1 << 9;
        if ((eq & EquipmentFailureFlags.Radio) != 0) mask |= 1 << 10;
        if ((eq & (EquipmentFailureFlags.GunsLeft | EquipmentFailureFlags.GunsRight | EquipmentFailureFlags.GunsNose)) != 0) mask |= 1 << 11;
        if ((eq & EquipmentFailureFlags.ControlCables) != 0) mask |= 1 << 12;
        if ((eq & EquipmentFailureFlags.EngineControls) != 0) mask |= 1 << 13;
        if ((eq & EquipmentFailureFlags.FuelTransfer) != 0) mask |= 1 << 14;
        if ((af.DetachedMask & WingTailLossMask) != 0u) mask |= 1 << 15;
        return mask;
    }

    private void FormatDamageTagStrip(int mask)
    {
        if (mask == 0) { _damageStripLine1 = ""; _damageStripLine2 = ""; return; }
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
        void Add(int bit, string label) { if ((mask & (1 << bit)) != 0) AddLabel(label); }
        int fire = mask & 3;
        if (fire == 3) AddLabel("ENG/FUEL FIRE");
        else if (fire == 2) AddLabel("ENG FIRE");
        else if (fire == 1) AddLabel("FIRE");
        Add(2, "FUEL LEAK"); Add(3, "FUEL EMPTY"); Add(5, "OIL LOSS"); Add(4, "COOLANT LOSS");
        Add(6, "OVERHEAT"); Add(15, "WING/TAIL LOSS"); Add(7, "ELEC FAIL"); Add(8, "HYD FAIL");
        Add(9, "INST FAIL"); Add(10, "RADIO OUT"); Add(11, "GUNS JAM"); Add(12, "CABLE DMG");
        Add(13, "ENG CONTROLS"); Add(14, "FUEL XFER");
        _damageStripLine1 = _sb.ToString();
        _damageStripLine2 = _sb2.ToString();
    }

    private string LookupPercent(int pct) =>
        (uint)pct < (uint)PercentStrings.Length ? PercentStrings[pct] : FormatIntSuffix(pct, "%");

    private string FormatInt(int value)
    {
        _sb.Clear();
        AppendFormatted(_sb, value, "0");
        return _sb.ToString();
    }

    private string FormatIntSuffix(int value, string suffix)
    {
        _sb.Clear();
        AppendFormatted(_sb, value, "0");
        _sb.Append(suffix);
        return _sb.ToString();
    }

    private string FormatSignedTenths(int tenths, string suffix)
    {
        _sb.Clear();
        if (tenths >= 0)
        {
            _sb.Append('+');
        }
        else
        {
            _sb.Append('-');
            tenths = -tenths;
        }

        AppendFormatted(_sb, tenths / 10, "0");
        _sb.Append('.');
        AppendFormatted(_sb, tenths % 10, "0");
        _sb.Append(suffix);
        return _sb.ToString();
    }

    private string FormatManifoldSub(int inHgInt, int ataTenths)
    {
        _sb.Clear();
        AppendFormatted(_sb, inHgInt, "0");
        _sb.Append("\" ");
        AppendFormatted(_sb, ataTenths / 10, "0");
        _sb.Append('.');
        AppendFormatted(_sb, ataTenths % 10, "0");
        _sb.Append('a');
        return _sb.ToString();
    }

    private string FormatFuelText(int pct, int mainKg, int dropKg, bool feedingDrop)
    {
        _sb.Clear();
        if (feedingDrop)
        {
            AppendFormatted(_sb, pct, "0");
            _sb.Append("% +");
            AppendFormatted(_sb, dropKg, "0");
            _sb.Append('k');
        }
        else
        {
            AppendFormatted(_sb, pct, "0");
            _sb.Append("% ");
            AppendFormatted(_sb, mainKg, "0");
            _sb.Append('k');
        }

        return _sb.ToString();
    }

    private string FormatTrimSummary(HudEngineGaugeModel m)
    {
        _sb.Clear();
        _sb.Append('E');
        AppendTrimValue(_sb, m.TrimElevatorFitted, m.TrimElevator);
        _sb.Append(" A");
        AppendTrimValue(_sb, m.TrimAileronFitted, m.TrimAileron);
        _sb.Append(" R");
        AppendTrimValue(_sb, m.TrimRudderFitted, m.TrimRudder);
        return _sb.ToString();
    }

    private static void AppendTrimValue(StringBuilder sb, bool fitted, double value)
    {
        if (!fitted)
        {
            sb.Append('—');
            return;
        }

        Span<char> buffer = stackalloc char[16];
        if (value.TryFormat(buffer, out int written, "+0.00;-0.00;0.00", CultureInfo.InvariantCulture))
        {
            sb.Append(buffer[..written]);
        }
    }

    private static void AppendFormatted(StringBuilder sb, int value, ReadOnlySpan<char> format)
    {
        Span<char> buffer = stackalloc char[16];
        if (value.TryFormat(buffer, out int written, format, CultureInfo.InvariantCulture))
        {
            sb.Append(buffer[..written]);
        }
    }

    private static string[] BuildPercentTable()
    {
        var table = new string[131];
        for (int i = 0; i < table.Length; i++)
        {
            table[i] = string.Create(CultureInfo.InvariantCulture, $"{i}%");
        }

        return table;
    }
}
