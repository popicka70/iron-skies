using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Immutable per-frame snapshot driving <see cref="BombsightOverlay"/> and
/// <see cref="BombingHudStrip"/> (Spec 0061 / ADR-0030 frozen contract).
/// </summary>
public readonly record struct BombsightOverlayState(
    bool Active,
    BombsightKind Sight,
    string VariantId,
    BombsightSolution Solution,
    double TargetAltitudeM,
    double CourseOffsetDeg,
    double RateBiasMs,
    double WindSpeedMs,
    double WindDirDeg,
    bool AutopilotEngaged,
    BombingAutopilotMode AutopilotMode,
    bool AutoReleaseArmed,
    bool BayReady,
    double BayOpenFraction,
    bool DiveBrakesDeployed,
    float DiveBrakeFraction,
    BombFuzeMode FuzeMode,
    ReleaseMode ReleaseMode,
    double TrainIntervalSec,
    StationGroupFilter StationGroup,
    int RemainingBombs,
    bool HasInteriorCutout,
    double HeadingRad,
    double BankRad,
    double PitchRad,
    double SpeedMs,
    bool HasTarget = false,
    bool TargetOnScreen = false,
    float TargetScreenX = 0.0f,
    float TargetScreenY = 0.0f);

/// <summary>
/// Period-authentic WW2 optical bombsight eyepiece and reflector sight overlay.
/// Renders strictly via Godot <see cref="CanvasItem._Draw"/> on a full-rect child control
/// with pre-allocated vertex scratch buffers and quantized string caching (zero per-frame
/// heap allocations, zero processing when hidden). Never draws floating 3D CCIP diamonds.
/// </summary>
public sealed partial class BombsightOverlay : CanvasLayer
{
    private const int VignetteSegments = 96;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private const double MsToKt = 1.94384449;
    private const double MsToKmh = 3.6;
    private const double MToFt = 3.2808399;
    private const double MaxGimbalRad = 25.0 * System.Math.PI / 180.0;

    private static readonly Vector2[] UnitCircle = BuildUnitCircle(VignetteSegments);

    private readonly Vector2[] _quad = new Vector2[4];
    private readonly Vector2[] _tri = new Vector2[3];

    private ReticleCanvas _canvas = null!;
    private Font _font = null!;
    private BombsightOverlayState _state;
    private bool _visibleMode;
    private bool _hasSnapshot;
    private bool _flashOn = true;
    private double _flashTimer;

    // Quantized change-detection cache so strings rebuild only when displayed values change.
    private BombsightKind _qSight;
    private string _qVariant = string.Empty;
    private string _qLang = string.Empty;
    private int _qAlt;
    private int _qHeightFt;
    private int _qTrailMrad;
    private int _qDriftTenths;
    private int _qRateTenths;
    private int _qCourseTenths;
    private int _qDropTenths;
    private int _qSightTenths;
    private int _qGspdKmh;
    private int _qGspdKt;
    private int _qWindHalfMs;
    private int _qWindKt;
    private int _qWindDir;
    private int _qPdiPct;
    private int _qDiveTenths;
    private int _qBankTenths;
    private int _qPitchTenths;
    private int _qMil;
    private int _qStrich;
    private int _qIntervalCs;
    private int _qBombs;
    private int _qBayPct;
    private int _qBrakePct;
    private int _qFlags;
    private int _qTargetPxX;
    private int _qTargetPxY;
    private BombFuzeMode _qFuze;
    private ReleaseMode _qMode;
    private StationGroupFilter _qGroup;
    private BombingAutopilotMode _qApMode;

    // Cached formatted strings (zero allocations while values remain within quantization step).
    private string _txtAlt = "0 m";
    private string _txtAltFt = "0 ft";
    private string _txtTrail = "0 mil";
    private string _txtTrailDe = "0 Str";
    private string _txtTrailM = "0 m";
    private string _txtDrift = "0.0°";
    private string _txtRate = "0.0 m/s";
    private string _txtCourse = "0.0°";
    private string _txtDropAng = "0.0°";
    private string _txtSightAng = "0.0°";
    private string _txtGspdKmh = "0 km/h";
    private string _txtGspdKt = "0 kt";
    private string _txtWindKt = "0 kt";
    private string _txtWindDir = "000°";
    private string _txtTvFts = "750 ft/s";
    private string _txtDiveDeg = "0°";
    private string _txtMil = "0 mil";
    private string _txtStrich = "0 Str";
    private string _txtBombs = "0";
    private string _txtInterval = "0.50 s";
    private string _txtMode = "SINGLE";
    private string _txtFuze = "AUTO";
    private string _txtApBadge = "OFF";
    private string _txtBayInterlock = "BAY INTERLOCK";
    private string _txtPulloutWarn = "PULL UP";
    private string _txtOpaqueChinNote = string.Empty;
    private string _txtSolidNoseNote = string.Empty;
    private string _txtSolInvalid = "NO SOLUTION";
    private string _txtVariantLabel = string.Empty;
    private string _txtAutoRelOn = "AUTO REL: ARMED";
    private string _txtAutoRelOff = "AUTO REL: OFF";
    private string _txtDiveBrakeOn = "BRAKES: OUT";
    private string _txtDiveBrakeOff = "BRAKES: IN";
    private string _txtDropSightPair = "0.0° / 0.0°";
    private string _txtWindPair = "0 kt / 000°";
    private string _txtModeBombsPair = "SINGLE · 0";
    private string _txtTrailPairDe = "0 m · 0 Str";
    private string _txtVariantDep = string.Empty;
    private string _txtGroup = "ALL";
    private string _txtBayShort = "BAY";
    private string _txtBtnDrop = "DROP";
    private string _txtBtnReset = "RESET";
    private string _txtBtnExit = "EXIT";
    private string _txtTargetLocked = "TGT LOCK";

    private sealed partial class ReticleCanvas : Control
    {
        private readonly BombsightOverlay _owner;

        public ReticleCanvas(BombsightOverlay owner)
        {
            _owner = owner;
            Name = "BombsightReticleCanvas";
            MouseFilter = MouseFilterEnum.Stop;
        }

        public override bool _HasPoint(Vector2 point) => _owner.HitTableCapturesPoint(point);

        public override void _GuiInput(InputEvent @event) => _owner.HandleCanvasGuiInput(this, @event);

        public override void _Draw() => _owner.DrawReticle(this);
    }

    public override void _Ready()
    {
        Layer = 8;
        Name = "BombsightOverlay";
        _font = ThemeDB.FallbackFont;

        _canvas = new ReticleCanvas(this);
        _canvas.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        AddChild(_canvas);

        Visible = false;
        _canvas.Visible = false;
        SetProcess(false);
        LocalizationService.LanguageChanged += OnLanguageChanged;
        RefreshLocalizedConstants();
    }

    public override void _ExitTree()
    {
        LocalizationService.LanguageChanged -= OnLanguageChanged;
    }

    /// <summary>Updates the overlay state; rebuilds strings and schedules redraw only on change.</summary>
    public void SetState(in BombsightOverlayState state)
    {
        _state = state;
        bool shouldShow = _visibleMode && state.Active && state.Sight != BombsightKind.None;

        if (!shouldShow)
        {
            if (Visible)
            {
                Visible = false;
                if (_canvas is not null)
                {
                    _canvas.Visible = false;
                }

                ResetInteractionState();
                SetProcess(false);
            }

            return;
        }

        bool becameVisible = !Visible;
        if (becameVisible)
        {
            Visible = true;
            if (_canvas is not null)
            {
                _canvas.Visible = true;
            }
        }

        bool needFlash = state.Solution.PulloutWarning;
        if (needFlash)
        {
            SetProcess(true);
        }
        else
        {
            _flashOn = true;
            _flashTimer = 0.0;
            SetProcess(false);
        }

        if (_canvas is null)
        {
            return;
        }

        if (RefreshCacheIfDirty(in state) || becameVisible)
        {
            _canvas.QueueRedraw();
        }
    }

    /// <summary>Controls whether the overlay is allowed to display (hidden outside sight/cockpit views).</summary>
    public void SetVisibleMode(bool visible)
    {
        if (_visibleMode == visible)
        {
            return;
        }

        _visibleMode = visible;
        SetState(in _state);
    }

    public override void _Process(double delta)
    {
        if (!Visible || !_state.Active || !_state.Solution.PulloutWarning)
        {
            SetProcess(false);
            return;
        }

        _flashTimer += delta;
        bool nextFlash = ((int)(_flashTimer * 5.0) & 1) == 0;
        if (nextFlash != _flashOn)
        {
            _flashOn = nextFlash;
            _canvas?.QueueRedraw();
        }
    }

    private void OnLanguageChanged()
    {
        RefreshLocalizedConstants();
        _hasSnapshot = false;
        if (Visible && _state.Active)
        {
            RefreshCacheIfDirty(in _state);
            _canvas?.QueueRedraw();
        }
    }

    private void RefreshLocalizedConstants()
    {
        _qLang = LocalizationService.CurrentLanguage;
        _txtBayInterlock = LocalizationService.Tr("bombing.hud.bay_interlock");
        _txtPulloutWarn = LocalizationService.Tr("bombing.hud.pullout_warn");
        _txtOpaqueChinNote = LocalizationService.Tr("bombing.station.opaque_chin_note");
        _txtSolidNoseNote = LocalizationService.Tr("bombing.station.solid_nose_note");
        _txtSolInvalid = LocalizationService.Tr("bombing.hud.solution_invalid");
        _txtAutoRelOn = LocalizationService.Tr("bombing.hud.auto_release_armed");
        _txtAutoRelOff = LocalizationService.Tr("bombing.hud.auto_release_off");
        _txtDiveBrakeOn = LocalizationService.Tr("bombing.hud.dive_brakes_on");
        _txtDiveBrakeOff = LocalizationService.Tr("bombing.hud.dive_brakes_off");
        _txtBtnDrop = TrOrDefault("bombing.ui.drop", "DROP");
        _txtBtnReset = TrOrDefault("bombing.ui.reset", "RESET");
        _txtBtnExit = TrOrDefault("bombing.ui.exit", "EXIT");
        _txtTargetLocked = TrOrDefault("bombing.ui.target_locked", "TGT LOCK");
    }

    private static string TrOrDefault(string key, string fallback) =>
        LocalizationService.Catalog.ContainsKey(key) ? LocalizationService.Tr(key) : fallback;

    private bool RefreshCacheIfDirty(in BombsightOverlayState s)
    {
        double safeAltM = s.TargetAltitudeM > 5.0
            ? s.TargetAltitudeM
            : (s.Solution.Valid && System.Math.Abs(System.Math.Tan(s.Solution.DropAngleRad)) > 0.05
                ? s.Solution.HorizontalRangeM / System.Math.Tan(s.Solution.DropAngleRad)
                : 0.0);
        double trailMrad = safeAltM > 5.0 && s.Solution.Valid
            ? DeterministicMath.Atan2(s.Solution.TrailMeters, safeAltM) * 1000.0
            : 0.0;

        int qAlt = RoundToInt(s.TargetAltitudeM * 0.1) * 10;
        int qHeightFt = RoundToInt(s.TargetAltitudeM * MToFt * 0.01) * 100;
        int qTrailMrad = RoundToInt(trailMrad);
        int qDrift = RoundToInt(s.Solution.DriftAngleRad * RadToDeg * 10.0);
        int qRate = RoundToInt(s.RateBiasMs * 10.0);
        int qCourse = RoundToInt(s.CourseOffsetDeg * 10.0);
        int qDrop = RoundToInt(s.Solution.DropAngleRad * RadToDeg * 10.0);
        int qSight = RoundToInt(s.Solution.CurrentSightAngleRad * RadToDeg * 10.0);
        double gspd = s.Solution.Valid && s.Solution.GroundSpeedMs > 0.5 ? s.Solution.GroundSpeedMs : s.SpeedMs;
        int qGspdKmh = RoundToInt(gspd * MsToKmh);
        int qGspdKt = RoundToInt(gspd * MsToKt);
        int qWindHalf = RoundToInt(s.WindSpeedMs * 2.0);
        int qWindKt = RoundToInt(s.WindSpeedMs * MsToKt);
        int qWindDir = ((RoundToInt(s.WindDirDeg) % 360) + 360) % 360;
        int qPdi = RoundToInt(s.Solution.PdiDeflectionNorm * 100.0);
        int qDive = RoundToInt(-s.PitchRad * RadToDeg * 10.0);
        int qBank = RoundToInt(s.BankRad * RadToDeg * 10.0);
        int qPitch = RoundToInt(s.PitchRad * RadToDeg * 10.0);
        int qMil = RoundToInt(s.Solution.MilDepression);
        int qStrich = RoundToInt(s.Solution.StrichDepression);
        int qIntervalCs = RoundToInt(s.TrainIntervalSec * 100.0);
        int qBayPct = RoundToInt(s.BayOpenFraction * 100.0);
        int qBrakePct = RoundToInt(s.DiveBrakeFraction * 100.0);
        int qFlags = (s.AutopilotEngaged ? 1 : 0)
            | (s.AutoReleaseArmed ? 2 : 0)
            | (s.BayReady ? 4 : 0)
            | (s.DiveBrakesDeployed ? 8 : 0)
            | (s.HasInteriorCutout ? 16 : 0)
            | (s.Solution.Valid ? 32 : 0)
            | (s.Solution.AutoReleaseReady ? 64 : 0)
            | (s.Solution.PulloutWarning ? 128 : 0)
            | (s.HasTarget ? 256 : 0)
            | (s.TargetOnScreen ? 512 : 0);
        int qTargetPxX = s.TargetOnScreen ? RoundToInt(s.TargetScreenX * 0.5) : 0;
        int qTargetPxY = s.TargetOnScreen ? RoundToInt(s.TargetScreenY * 0.5) : 0;

        string variant = s.VariantId ?? string.Empty;
        string lang = LocalizationService.CurrentLanguage;

        if (_hasSnapshot
            && _qSight == s.Sight
            && string.Equals(_qVariant, variant, StringComparison.Ordinal)
            && string.Equals(_qLang, lang, StringComparison.Ordinal)
            && _qAlt == qAlt
            && _qHeightFt == qHeightFt
            && _qTrailMrad == qTrailMrad
            && _qDriftTenths == qDrift
            && _qRateTenths == qRate
            && _qCourseTenths == qCourse
            && _qDropTenths == qDrop
            && _qSightTenths == qSight
            && _qGspdKmh == qGspdKmh
            && _qGspdKt == qGspdKt
            && _qWindHalfMs == qWindHalf
            && _qWindKt == qWindKt
            && _qWindDir == qWindDir
            && _qPdiPct == qPdi
            && _qDiveTenths == qDive
            && _qBankTenths == qBank
            && _qPitchTenths == qPitch
            && _qMil == qMil
            && _qStrich == qStrich
            && _qIntervalCs == qIntervalCs
            && _qBombs == s.RemainingBombs
            && _qBayPct == qBayPct
            && _qBrakePct == qBrakePct
            && _qFlags == qFlags
            && _qTargetPxX == qTargetPxX
            && _qTargetPxY == qTargetPxY
            && _qFuze == s.FuzeMode
            && _qMode == s.ReleaseMode
            && _qGroup == s.StationGroup
            && _qApMode == s.AutopilotMode)
        {
            return false;
        }

        _hasSnapshot = true;
        _qSight = s.Sight;
        _qVariant = variant;
        _qLang = lang;
        _qAlt = qAlt;
        _qHeightFt = qHeightFt;
        _qTrailMrad = qTrailMrad;
        _qDriftTenths = qDrift;
        _qRateTenths = qRate;
        _qCourseTenths = qCourse;
        _qDropTenths = qDrop;
        _qSightTenths = qSight;
        _qGspdKmh = qGspdKmh;
        _qGspdKt = qGspdKt;
        _qWindHalfMs = qWindHalf;
        _qWindKt = qWindKt;
        _qWindDir = qWindDir;
        _qPdiPct = qPdi;
        _qDiveTenths = qDive;
        _qBankTenths = qBank;
        _qPitchTenths = qPitch;
        _qMil = qMil;
        _qStrich = qStrich;
        _qIntervalCs = qIntervalCs;
        _qBombs = s.RemainingBombs;
        _qBayPct = qBayPct;
        _qBrakePct = qBrakePct;
        _qFlags = qFlags;
        _qTargetPxX = qTargetPxX;
        _qTargetPxY = qTargetPxY;
        _qFuze = s.FuzeMode;
        _qMode = s.ReleaseMode;
        _qGroup = s.StationGroup;
        _qApMode = s.AutopilotMode;

        CultureInfo inv = CultureInfo.InvariantCulture;
        _txtAlt = $"{qAlt} m";
        _txtAltFt = $"{qHeightFt} ft";
        _txtTrail = $"{qTrailMrad} mil";
        _txtTrailDe = $"{RoundToInt(trailMrad * 6000.0 / 6283.1853)} Str";
        _txtTrailM = $"{RoundToInt(s.Solution.TrailMeters)} m";
        _txtDrift = $"{(qDrift * 0.1).ToString("+0.0;-0.0;0.0", inv)}°";
        _txtRate = $"{(qRate * 0.1).ToString("+0.0;-0.0;0.0", inv)} m/s";
        _txtCourse = $"{(qCourse * 0.1).ToString("+0.0;-0.0;0.0", inv)}°";
        _txtDropAng = $"{(qDrop * 0.1).ToString("0.0", inv)}°";
        _txtSightAng = $"{(qSight * 0.1).ToString("0.0", inv)}°";
        _txtGspdKmh = $"{qGspdKmh} km/h";
        _txtGspdKt = $"{qGspdKt} kt";
        _txtWindKt = $"{qWindKt} kt";
        _txtWindDir = $"{qWindDir:000}°";
        _txtTvFts = s.Solution.TimeOfFallSeconds > 0.5 && safeAltM > 5.0
            ? $"{RoundToInt(System.Math.Clamp(s.Solution.TimeOfFallSeconds > 0 ? 750.0 + (trailMrad - 150.0) * -2.2 : 750.0, 500.0, 1500.0))} ft/s"
            : "750 ft/s";
        _txtDiveDeg = $"{RoundToInt(-s.PitchRad * RadToDeg)}°";
        _txtMil = $"{qMil} mil";
        _txtStrich = $"{qStrich} Str";
        _txtBombs = s.RemainingBombs.ToString(inv);
        _txtInterval = LocalizationService.Tr("bombing.hud.interval_fmt", (qIntervalCs * 0.01).ToString("0.00", inv));
        _txtMode = FormatReleaseMode(s.ReleaseMode);
        _txtFuze = FormatFuzeMode(s.FuzeMode);
        _txtGroup = FormatStationGroup(s.StationGroup);
        _txtBayShort = FormatBayShort(s.BayReady, s.BayOpenFraction);
        _txtApBadge = s.AutopilotEngaged ? FormatApMode(s.AutopilotMode) : LocalizationService.Tr("bombing.ap.off");
        _txtVariantLabel = FormatVariantLabel(s.Sight, variant);
        _txtDropSightPair = $"{_txtDropAng} / {_txtSightAng}";
        _txtWindPair = $"{_txtWindKt} / {_txtWindDir}";
        _txtModeBombsPair = $"{_txtMode} · {_txtBombs}";
        _txtTrailPairDe = $"{_txtTrailM} · {_txtTrailDe}";
        bool isGermanVariant = variant is "revi-16b" or "ez42" or "bza-1";
        _txtVariantDep = $"{_txtVariantLabel}  ·  {(isGermanVariant ? _txtStrich : _txtMil)}";
        return true;
    }

    private void DrawReticle(Control c)
    {
        if (!_state.Active || _state.Sight == BombsightKind.None)
        {
            return;
        }

        Vector2 size = c.Size;
        if (size.X < 64.0f || size.Y < 64.0f)
        {
            return;
        }

        Vector2 center = size * 0.5f;
        float minDim = Mathf.Min(size.X, size.Y);

        switch (_state.Sight)
        {
            case BombsightKind.NordenM9:
                DrawNordenM9(c, size, center, minDim);
                break;
            case BombsightKind.RafMk14:
            case BombsightKind.RafSabs:
                DrawRafMk14(c, size, center, minDim, isSabs: _state.Sight == BombsightKind.RafSabs);
                break;
            case BombsightKind.Lotfe7:
                DrawLotfe7(c, size, center, minDim, isPeriscope7K: false);
                break;
            case BombsightKind.Lotfe7K:
                DrawLotfe7(c, size, center, minDim, isPeriscope7K: true);
                break;
            case BombsightKind.Stuvi5B:
                DrawStuvi5B(c, size, center, minDim);
                break;
            case BombsightKind.GoerzGv219:
                DrawGoerzGv219(c, size, center, minDim);
                break;
            case BombsightKind.ReflectorDive:
                DrawReflectorDive(c, size, center, minDim);
                break;
        }
    }

    private static Vector2[] BuildUnitCircle(int segments)
    {
        var pts = new Vector2[segments];
        for (int i = 0; i < segments; i++)
        {
            float angle = i * (Mathf.Tau / segments);
            pts[i] = new Vector2(Mathf.Cos(angle), Mathf.Sin(angle));
        }

        return pts;
    }

    private static int RoundToInt(double v) =>
        double.IsFinite(v) ? (int)System.Math.Round(v) : 0;

    private static string FormatReleaseMode(ReleaseMode mode) => mode switch
    {
        ReleaseMode.Single => LocalizationService.Tr("bombing.mode.single"),
        ReleaseMode.Pairs => LocalizationService.Tr("bombing.mode.pairs"),
        ReleaseMode.Train => LocalizationService.Tr("bombing.mode.train"),
        ReleaseMode.Salvo => LocalizationService.Tr("bombing.mode.salvo"),
        _ => LocalizationService.Tr("bombing.mode.single"),
    };

    private static string FormatFuzeMode(BombFuzeMode mode) => mode switch
    {
        BombFuzeMode.Auto => LocalizationService.Tr("bombing.fuze.auto"),
        BombFuzeMode.Safe => LocalizationService.Tr("bombing.fuze.safe"),
        BombFuzeMode.Instant => LocalizationService.Tr("bombing.fuze.instant"),
        BombFuzeMode.ShortDelay => LocalizationService.Tr("bombing.fuze.short_delay"),
        BombFuzeMode.LowLevel => LocalizationService.Tr("bombing.fuze.low_level"),
        BombFuzeMode.Skip => LocalizationService.Tr("bombing.fuze.skip"),
        _ => LocalizationService.Tr("bombing.fuze.auto"),
    };

    private static string FormatApMode(BombingAutopilotMode mode) => mode switch
    {
        BombingAutopilotMode.LevelHold => LocalizationService.Tr("bombing.ap.level"),
        BombingAutopilotMode.C1 => LocalizationService.Tr("bombing.ap.c1"),
        BombingAutopilotMode.KurssteuerungK4u => LocalizationService.Tr("bombing.ap.k4u"),
        BombingAutopilotMode.PatinPds => LocalizationService.Tr("bombing.ap.patin"),
        BombingAutopilotMode.VirtualPilotPdi => LocalizationService.Tr("bombing.ap.pdi"),
        _ => LocalizationService.Tr("bombing.ap.off"),
    };

    private static string FormatStationGroup(StationGroupFilter group) => group switch
    {
        StationGroupFilter.InternalBay => LocalizationService.Tr("bombing.group.internal"),
        StationGroupFilter.ExternalRacks => LocalizationService.Tr("bombing.group.external"),
        _ => LocalizationService.Tr("bombing.group.all"),
    };

    private static string FormatBayShort(bool bayReady, double bayOpenFraction)
    {
        if (bayOpenFraction < 0.0)
        {
            return string.Empty;
        }

        if (bayReady && bayOpenFraction >= 0.90)
        {
            return LocalizationService.Tr("bombing.bay.open");
        }

        return bayOpenFraction <= 0.02
            ? LocalizationService.Tr("bombing.bay.closed")
            : LocalizationService.Tr("bombing.bay.opening");
    }

    private static string FormatVariantLabel(BombsightKind kind, string variantId)
    {
        if (string.IsNullOrWhiteSpace(variantId))
        {
            return kind switch
            {
                BombsightKind.NordenM9 => "NORDEN M-9",
                BombsightKind.RafMk14 => "MK XIV",
                BombsightKind.RafSabs => "SABS MK II",
                BombsightKind.Lotfe7 => "LOTFE 7C",
                BombsightKind.Lotfe7K => "LOTFE 7K",
                BombsightKind.Stuvi5B => "STUVI 5B",
                BombsightKind.GoerzGv219 => "GV 219d",
                BombsightKind.ReflectorDive => "REFLECTOR",
                _ => string.Empty,
            };
        }

        return variantId.ToUpperInvariant() switch
        {
            "K14A" => "K-14A FIXED",
            "EZ42" => "EZ 42 FIXED",
            "REVI-16B" => "REVI 16B",
            "MK2" => "MK II",
            "MK2-STAR" => "MK II*",
            "GGS-MK2D" => "G.G.S. MK IID",
            "N-3B" => "N-3B",
            "BZA-1" => "BZA 1",
            "NORDEN-M9" => "NORDEN M-9",
            "MK14-VECTOR" => "MK XIV",
            "SABS-MK2" => "SABS MK II",
            "LOTFE-7C" => "LOTFE 7C",
            "LOTFE-7D" => "LOTFE 7D",
            "LOTFE-7H" => "LOTFE 7H",
            "LOTFE-7K" => "LOTFE 7K",
            "STUVI-5B" => "STUVI 5B",
            "GV-219D" => "GV 219d",
            _ => variantId.ToUpperInvariant(),
        };
    }
}
