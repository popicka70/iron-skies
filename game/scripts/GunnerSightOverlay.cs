using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>Immutable per-frame state for <see cref="GunnerSightOverlay"/>.</summary>
public readonly record struct GunnerSightOverlayState(
    bool Active,
    int MountIndex,
    int MountCount,
    string MountName,
    string GunName,
    int GunCount,
    int Ammo,
    int InitialAmmo,
    GunnerState CrewState,
    bool IsOccluded,
    bool IsZoomed,
    bool IsFiring,
    double AzimuthDeg,
    double ElevationDeg,
    double TargetAzimuthDeg,
    double TargetElevationDeg,
    double AzimuthCenterDeg,
    double AzimuthHalfSpanDeg,
    bool IsFull360,
    double ElevationMinDeg,
    double ElevationMaxDeg,
    bool BoreOnScreen,
    float BoreScreenX,
    float BoreScreenY,
    bool ComputingSight,
    bool HasHeroStation = false,
    bool IsObserverStation = false,
    string StationDisplayNameKey = "",
    GunFeedKind FeedKind = GunFeedKind.Belt,
    int AmmoInMag = -1,
    int MagazineCapacity = 0,
    int ReserveMagazines = 0,
    bool IsReloading = false,
    float ReloadProgress = 0.0f,
    float BarrelHeat = 0.0f,
    bool IsOverheated = false,
    bool TriggerBlockedByCutout = false,
    GunnerRoe AiRoe = GunnerRoe.FireAtWill,
    GunnerRangeBand AiRangeBand = GunnerRangeBand.Long,
    bool HudVisible = true,
    bool IsWeaponOperating = true,
    string ModeToggleKeyLabel = "~");

/// <summary>
/// Spec 0095 defensive gunner / observer station HUD overlay (zero per-frame allocations).
/// Retires the 2D arcade deflection crosshair, bore pip, and arc bars whenever a hero 3D
/// station interior is active (<see cref="GunnerSightOverlayState.HasHeroStation"/> == true),
/// retaining the 2D sight strictly as legacy fallback matching <see cref="HudMessagePolicy"/>.
/// Renders a compact top-left station plaque (clear of top-right <see cref="BombingHudStrip"/>),
/// localized station/weapon/ammo/mode/AI-ROE status, and diegetic HUD-gated status badges.
/// </summary>
public sealed partial class GunnerSightOverlay : CanvasLayer
{
    private static readonly Color SightAmber = new(0.98f, 0.84f, 0.36f, 0.86f);
    private static readonly Color SightAmberDim = new(0.96f, 0.82f, 0.36f, 0.42f);
    private static readonly Color BoreReady = new(0.38f, 0.96f, 0.52f, 0.92f);
    private static readonly Color BoreSlewing = new(0.98f, 0.78f, 0.28f, 0.88f);
    private static readonly Color BoreBlocked = new(0.98f, 0.28f, 0.22f, 0.95f);
    private static readonly Color PanelBg = new(0.032f, 0.044f, 0.042f, 0.82f);
    private static readonly Color PanelBorder = new(0.38f, 0.43f, 0.36f, 0.86f);
    private static readonly Color ModeTrackBg = new(0.18f, 0.16f, 0.06f, 0.94f);
    private static readonly Color ModeAdsBg = new(0.42f, 0.32f, 0.08f, 0.94f);
    private static readonly Color ModeSafeBg = new(0.08f, 0.20f, 0.27f, 0.94f);
    private static readonly Color ModeObsBg = new(0.10f, 0.14f, 0.13f, 0.92f);
    private static readonly Color TextPrimary = new(0.95f, 0.94f, 0.86f, 0.96f);
    private static readonly Color TextMuted = new(0.75f, 0.78f, 0.72f, 0.88f);
    private static readonly Color WarnBg = new(0.54f, 0.13f, 0.08f, 0.92f);
    private static readonly Color AmberBg = new(0.42f, 0.27f, 0.06f, 0.92f);
    private static readonly Color SafeBannerBg = new(0.06f, 0.18f, 0.25f, 0.94f);
    private static readonly Color BarTrackBg = new(0.10f, 0.12f, 0.11f, 0.90f);
    private static readonly Color HeatWarm = new(0.94f, 0.64f, 0.20f, 0.92f);
    private static readonly Color HeatHot = new(0.96f, 0.24f, 0.16f, 0.96f);
    private static readonly Color RoeHoldCol = new(0.95f, 0.76f, 0.28f, 0.92f);

    private Color _liveAccent = SightAmber;
    private Color _safeAccent = new(0.36f, 0.80f, 0.98f, 0.96f);
    private Color _panelBg = PanelBg;
    private Color _panelBorder = PanelBorder;
    private Color _textPrimary = TextPrimary;
    private Color _textMuted = TextMuted;
    private ColorVisionMode _qColorVision;
    private bool _qHighContrast;
    private bool _accessibilityInit;

    private SightCanvas _canvas = null!;
    private Font _font = null!;
    private GunnerSightOverlayState _state;
    private bool _hasSnapshot;

    private int _qMountIndex = -1;
    private int _qMountCount;
    private int _qAmmo;
    private int _qInitialAmmo;
    private int _qAmmoInMag;
    private int _qMagCap;
    private int _qReserveMags;
    private int _qGunCount;
    private int _qAz;
    private int _qEl;
    private int _qBoreX;
    private int _qBoreY;
    private int _qReloadPct;
    private int _qHeatPct;
    private int _qFlags;
    private int _qHudScalePct;
    private GunnerState _qCrew;
    private GunFeedKind _qFeedKind;
    private GunnerRoe _qRoe;
    private GunnerRangeBand _qRange;
    private string _qMountName = string.Empty;
    private string _qDisplayKey = string.Empty;
    private string _qGunName = string.Empty;
    private string _qLang = string.Empty;
    private string _qModeKey = "~";

    private string _txtStation = string.Empty;
    private string _txtWeapon = string.Empty;
    private string _txtAmmo = string.Empty;
    private string _txtAiStatus = string.Empty;
    private string _txtCutout = "AIRFRAME CUTOUT";
    private string _txtReloading = "RELOADING";
    private string _txtOverheat = "BARREL OVERHEAT";
    private string _txtCrewWounded = "WOUNDED";
    private string _txtCrewKia = "CREW INCAPACITATED";
    private string _txtModeLiveTrack = "LIVE · TRACK";
    private string _txtModeLiveSight = "LIVE · SIGHT";
    private string _txtModeSafeCursor = "SAFE · SELECT";
    private string _txtModeObserver = "OBSERVER";
    private string _txtWeaponsSafeBanner = "WEAPONS SAFE — Click view or press ~ to operate";
    private string _txtRoeFire = "AI: FIRE AT WILL";
    private string _txtRoeHold = "AI: HOLD FIRE";
    private string _txtRangeClose = "RANGE: 350 m";
    private string _txtRangeNormal = "RANGE: 650 m";
    private string _txtRangeLong = "RANGE: 1000 m";
    private string _txtHintGunnerLive = "LMB Fire · RMB Sight · MMB Look · ~ Select Crew · F7/1-0 Switch · Shift+R Reload · F1 Pilot";
    private string _txtHintGunnerLiveLine1 = "LMB Fire · RMB Sight · MMB Look · ~ Select Crew";
    private string _txtHintGunnerLiveLine2 = "F7/1-0 Switch · Shift+R Reload · F1 Pilot";
    private string _txtHintGunnerSafe = "Click Silhouette / 1-0 Switch · Click View / ~ Operate · F1 Pilot";
    private string _txtHintGunnerSafeLine1 = "Click Silhouette / 1-0 Switch";
    private string _txtHintGunnerSafeLine2 = "Click View / ~ Operate · F1 Pilot";
    private string _txtHintObserver = "Click Silhouette / 1-0 Switch · RMB/MMB Look · F1 Pilot";
    private string _txtHintObserverLine1 = "Click Silhouette / 1-0 Switch";
    private string _txtHintObserverLine2 = "RMB/MMB Look · F1 Pilot";

    private sealed partial class SightCanvas : Control
    {
        private readonly GunnerSightOverlay _owner;

        public SightCanvas(GunnerSightOverlay owner)
        {
            _owner = owner;
            Name = "GunnerSightCanvas";
            MouseFilter = MouseFilterEnum.Ignore;
        }

        public override void _Draw() => _owner.DrawSight(this);
    }

    /// <summary>
    /// Policy rule matching <see cref="HudMessagePolicy.ShouldShowFallbackCrosshair"/>:
    /// draws the legacy 2D arcade deflection crosshair and bore pip ONLY when no hero 3D
    /// station interior exists and the station is a gunner seat with HUD enabled.
    /// </summary>
    public static bool ShouldDrawFallback2dCrosshair(in GunnerSightOverlayState state) =>
        state.Active && state.HudVisible && !state.HasHeroStation && !state.IsObserverStation;

    public override void _Ready()
    {
        Layer = 8;
        Name = "GunnerSightOverlay";
        _font = ThemeDB.FallbackFont;

        _canvas = new SightCanvas(this);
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

    public void SetState(in GunnerSightOverlayState state)
    {
        _state = state;
        if (!state.Active || !state.HudVisible)
        {
            if (Visible)
            {
                Visible = false;
                if (_canvas is not null)
                {
                    _canvas.Visible = false;
                }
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

        if (_canvas is null)
        {
            return;
        }

        if (RefreshCacheIfDirty(in state) || becameVisible)
        {
            _canvas.QueueRedraw();
        }
    }

    private void OnLanguageChanged()
    {
        RefreshLocalizedConstants();
        _hasSnapshot = false;
        if (Visible && _state.Active && _state.HudVisible)
        {
            RefreshCacheIfDirty(in _state);
            _canvas?.QueueRedraw();
        }
    }

    private void RefreshLocalizedConstants()
    {
        _qLang = LocalizationService.CurrentLanguage;
        _txtCutout = TrOrDefault("crew.hud.cutout", TrOrDefault("gunner.hud.interrupter", "AIRFRAME CUTOUT"));
        _txtReloading = TrOrDefault("crew.hud.reloading", "RELOADING");
        _txtOverheat = TrOrDefault("crew.hud.overheat", "BARREL OVERHEAT");
        _txtCrewWounded = TrOrDefault("gunner.hud.crew_wounded", "WOUNDED");
        _txtCrewKia = TrOrDefault("crew.hud.kia", TrOrDefault("gunner.hud.crew_killed", "CREW INCAPACITATED"));
        _txtModeLiveTrack = TrOrDefault("crew.hud.mode_live_track", "LIVE · TRACK");
        _txtModeLiveSight = TrOrDefault("crew.hud.mode_live_sight", "LIVE · SIGHT");
        _txtModeSafeCursor = TrOrDefault("crew.hud.mode_safe_cursor", "SAFE · SELECT");
        _txtModeObserver = TrOrDefault("crew.hud.mode_observer", "OBSERVER");
        _txtRoeFire = TrOrDefault("crew.hud.roe_fire_at_will", "AI: FIRE AT WILL");
        _txtRoeHold = TrOrDefault("crew.hud.roe_hold_fire", "AI: HOLD FIRE");
        _txtRangeClose = TrOrDefault("crew.hud.range_close", "RANGE: 350 m");
        _txtRangeNormal = TrOrDefault("crew.hud.range_normal", "RANGE: 650 m");
        _txtRangeLong = TrOrDefault("crew.hud.range_long", "RANGE: 1000 m");
        _txtHintObserver = TrOrDefault(
            "crew.hud.hint_observer_select",
            TrOrDefault("crew.hud.hint_observer", "Click Silhouette / 1-0 Switch · RMB/MMB Look · F1 Pilot"));
        SplitHintIntoBalancedLines(_txtHintObserver, out _txtHintObserverLine1, out _txtHintObserverLine2);
        RefreshModeKeyStrings(_qModeKey);
    }

    private void RefreshModeKeyStrings(string modeKey)
    {
        string key = string.IsNullOrEmpty(modeKey) ? "~" : modeKey;
        _txtWeaponsSafeBanner = LocalizationService.Catalog.ContainsKey("crew.hud.weapons_safe_banner")
            ? LocalizationService.TrFormat("crew.hud.weapons_safe_banner", key)
            : $"WEAPONS SAFE — Click view or press {key} to operate";
        _txtHintGunnerLive = LocalizationService.Catalog.ContainsKey("crew.hud.hint_gunner_live")
            ? LocalizationService.TrFormat("crew.hud.hint_gunner_live", key)
            : $"LMB Fire · RMB Sight · MMB Look · {key} Select Crew · F7/1-0 Switch · Shift+R Reload · F1 Pilot";
        _txtHintGunnerSafe = LocalizationService.Catalog.ContainsKey("crew.hud.hint_gunner_safe")
            ? LocalizationService.TrFormat("crew.hud.hint_gunner_safe", key)
            : $"Click Silhouette / 1-0 Switch · Click View / {key} Operate · F1 Pilot";
        SplitHintIntoBalancedLines(_txtHintGunnerLive, out _txtHintGunnerLiveLine1, out _txtHintGunnerLiveLine2);
        SplitHintIntoBalancedLines(_txtHintGunnerSafe, out _txtHintGunnerSafeLine1, out _txtHintGunnerSafeLine2);
    }

    private bool ApplyAccessibility(ColorVisionMode mode, bool highContrast)
    {
        if (_accessibilityInit && _qColorVision == mode && _qHighContrast == highContrast)
        {
            return false;
        }

        _accessibilityInit = true;
        _qColorVision = mode;
        _qHighContrast = highContrast;

        AccessibilityPalette p = AccessibilityModel.PaletteFor(mode);
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.84, highContrast);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.88, highContrast);
        _panelBg = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
        _panelBorder = UiAccessibility.ToColor(p.PanelBorder, borderAlpha);
        _textPrimary = highContrast ? new Color(0.99f, 1.00f, 0.99f) : UiAccessibility.ToColor(p.TextPrimary);
        _textMuted = UiAccessibility.ToColor(p.TextMuted);
        _liveAccent = UiAccessibility.ToColor(p.FocusHighlight);
        _safeAccent = UiAccessibility.ToColor(p.Accent);
        return true;
    }

    private static void SplitHintIntoBalancedLines(string hint, out string line1, out string line2)
    {
        if (string.IsNullOrWhiteSpace(hint))
        {
            line1 = string.Empty;
            line2 = string.Empty;
            return;
        }

        string trimmed = hint.Trim();
        const string sep = " · ";
        int bestIdx = -1;
        int bestMaxLen = int.MaxValue;
        int search = 0;
        while (search < trimmed.Length)
        {
            int idx = trimmed.IndexOf(sep, search, StringComparison.Ordinal);
            if (idx < 0)
            {
                break;
            }

            int leftLen = idx;
            int rightLen = trimmed.Length - (idx + sep.Length);
            int maxLen = Math.Max(leftLen, rightLen);
            if (maxLen < bestMaxLen)
            {
                bestMaxLen = maxLen;
                bestIdx = idx;
            }

            search = idx + sep.Length;
        }

        if (bestIdx > 0)
        {
            line1 = trimmed.Substring(0, bestIdx).TrimEnd();
            line2 = trimmed.Substring(bestIdx + sep.Length).TrimStart();
            return;
        }

        if (trimmed.Length > 44)
        {
            int mid = trimmed.Length / 2;
            int spaceIdx = -1;
            int bestDist = int.MaxValue;
            for (int i = 1; i < trimmed.Length - 1; i++)
            {
                if (trimmed[i] == ' ')
                {
                    int d = Math.Abs(i - mid);
                    if (d < bestDist)
                    {
                        bestDist = d;
                        spaceIdx = i;
                    }
                }
            }

            if (spaceIdx > 0)
            {
                line1 = trimmed.Substring(0, spaceIdx).TrimEnd();
                line2 = trimmed.Substring(spaceIdx + 1).TrimStart();
                return;
            }
        }

        line1 = trimmed;
        line2 = string.Empty;
    }

    private static string TrOrDefault(string key, string fallback) =>
        LocalizationService.Catalog.ContainsKey(key) ? LocalizationService.Tr(key) : fallback;

    private bool RefreshCacheIfDirty(in GunnerSightOverlayState s)
    {
        bool draw2d = ShouldDrawFallback2dCrosshair(in s);
        int qAz = draw2d ? (int)System.Math.Round(s.AzimuthDeg * 2.0) : 0;
        int qEl = draw2d ? (int)System.Math.Round(s.ElevationDeg * 2.0) : 0;
        int qBoreX = draw2d && s.BoreOnScreen ? (int)System.Math.Round(s.BoreScreenX) : int.MinValue;
        int qBoreY = draw2d && s.BoreOnScreen ? (int)System.Math.Round(s.BoreScreenY) : int.MinValue;
        int qReloadPct = s.IsReloading ? (int)System.Math.Round(Mathf.Clamp(s.ReloadProgress, 0.0f, 1.0f) * 100.0f) : 0;
        int qHeatPct = (int)System.Math.Round(Mathf.Clamp(s.BarrelHeat, 0.0f, 1.0f) * 100.0f);
        int qHudScalePct = (int)System.Math.Round(Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.4f) * 100.0f);
        bool a11yChanged = ApplyAccessibility(GameSettings.ColorVision, GameSettings.HudHighContrast);
        int qFlags = (s.IsOccluded ? 1 : 0)
            | (s.IsZoomed ? 2 : 0)
            | (s.IsFiring ? 4 : 0)
            | (s.BoreOnScreen ? 8 : 0)
            | (s.ComputingSight ? 16 : 0)
            | (s.HasHeroStation ? 32 : 0)
            | (s.IsObserverStation ? 64 : 0)
            | (s.IsReloading ? 128 : 0)
            | (s.IsOverheated ? 256 : 0)
            | (s.TriggerBlockedByCutout ? 512 : 0)
            | (s.IsWeaponOperating ? 1024 : 0);
        string mount = s.MountName ?? string.Empty;
        string displayKey = s.StationDisplayNameKey ?? string.Empty;
        string gun = s.GunName ?? string.Empty;
        string lang = LocalizationService.CurrentLanguage;
        string modeKey = string.IsNullOrEmpty(s.ModeToggleKeyLabel) ? "~" : s.ModeToggleKeyLabel;

        if (!a11yChanged
            && _hasSnapshot
            && _qMountIndex == s.MountIndex
            && _qMountCount == s.MountCount
            && _qAmmo == s.Ammo
            && _qInitialAmmo == s.InitialAmmo
            && _qAmmoInMag == s.AmmoInMag
            && _qMagCap == s.MagazineCapacity
            && _qReserveMags == s.ReserveMagazines
            && _qGunCount == s.GunCount
            && _qAz == qAz
            && _qEl == qEl
            && _qBoreX == qBoreX
            && _qBoreY == qBoreY
            && _qReloadPct == qReloadPct
            && _qHeatPct == qHeatPct
            && _qFlags == qFlags
            && _qHudScalePct == qHudScalePct
            && _qCrew == s.CrewState
            && _qFeedKind == s.FeedKind
            && _qRoe == s.AiRoe
            && _qRange == s.AiRangeBand
            && string.Equals(_qMountName, mount, StringComparison.Ordinal)
            && string.Equals(_qDisplayKey, displayKey, StringComparison.Ordinal)
            && string.Equals(_qGunName, gun, StringComparison.Ordinal)
            && string.Equals(_qLang, lang, StringComparison.Ordinal)
            && string.Equals(_qModeKey, modeKey, StringComparison.Ordinal))
        {
            return false;
        }

        bool modeKeyChanged = !_hasSnapshot
            || !string.Equals(_qModeKey, modeKey, StringComparison.Ordinal)
            || !string.Equals(_qLang, lang, StringComparison.Ordinal);

        bool stationChanged = !_hasSnapshot
            || _qMountIndex != s.MountIndex
            || _qMountCount != s.MountCount
            || _qGunCount != s.GunCount
            || ((_qFlags ^ qFlags) & 64) != 0
            || !string.Equals(_qMountName, mount, StringComparison.Ordinal)
            || !string.Equals(_qDisplayKey, displayKey, StringComparison.Ordinal)
            || !string.Equals(_qGunName, gun, StringComparison.Ordinal)
            || !string.Equals(_qLang, lang, StringComparison.Ordinal);
        bool ammoChanged = !_hasSnapshot
            || _qAmmo != s.Ammo
            || _qInitialAmmo != s.InitialAmmo
            || _qAmmoInMag != s.AmmoInMag
            || _qMagCap != s.MagazineCapacity
            || _qReserveMags != s.ReserveMagazines
            || _qFeedKind != s.FeedKind
            || _qGunCount != s.GunCount
            || !string.Equals(_qLang, lang, StringComparison.Ordinal);
        bool aiChanged = !_hasSnapshot
            || _qRoe != s.AiRoe
            || _qRange != s.AiRangeBand
            || !string.Equals(_qLang, lang, StringComparison.Ordinal);

        _hasSnapshot = true;
        _qMountIndex = s.MountIndex;
        _qMountCount = s.MountCount;
        _qAmmo = s.Ammo;
        _qInitialAmmo = s.InitialAmmo;
        _qAmmoInMag = s.AmmoInMag;
        _qMagCap = s.MagazineCapacity;
        _qReserveMags = s.ReserveMagazines;
        _qGunCount = s.GunCount;
        _qAz = qAz;
        _qEl = qEl;
        _qBoreX = qBoreX;
        _qBoreY = qBoreY;
        _qReloadPct = qReloadPct;
        _qHeatPct = qHeatPct;
        _qFlags = qFlags;
        _qHudScalePct = qHudScalePct;
        _qCrew = s.CrewState;
        _qFeedKind = s.FeedKind;
        _qRoe = s.AiRoe;
        _qRange = s.AiRangeBand;
        _qMountName = mount;
        _qDisplayKey = displayKey;
        _qGunName = gun;
        _qLang = lang;
        _qModeKey = modeKey;

        if (modeKeyChanged)
        {
            RefreshModeKeyStrings(modeKey);
        }

        if (stationChanged)
        {
            string localizedStation = ResolveLocalizedStationName(mount, displayKey);
            if (!s.IsObserverStation && s.MountCount > 0 && s.MountIndex >= 0)
            {
                _txtStation = LocalizationService.Catalog.ContainsKey("gunner.hud.station_fmt")
                    ? LocalizationService.TrFormat("gunner.hud.station_fmt", localizedStation, s.MountIndex + 1, s.MountCount)
                    : $"{localizedStation} ({s.MountIndex + 1}/{s.MountCount})";
            }
            else
            {
                _txtStation = localizedStation;
            }

            _txtWeapon = s.IsObserverStation
                ? string.Empty
                : (s.GunCount > 1 ? $"{s.GunCount}x {gun}" : gun);
        }

        if (ammoChanged)
        {
            int barrels = Math.Max(1, s.GunCount);
            if (s.IsObserverStation)
            {
                _txtAmmo = string.Empty;
            }
            else if (s.FeedKind == GunFeedKind.Drum && s.AmmoInMag >= 0)
            {
                int magRounds = s.AmmoInMag * barrels;
                int magCap = s.MagazineCapacity > 0 ? s.MagazineCapacity * barrels : 0;
                _txtAmmo = magCap > 0
                    ? string.Create(CultureInfo.InvariantCulture, $"{magRounds}/{magCap}  +{s.ReserveMagazines}")
                    : string.Create(CultureInfo.InvariantCulture, $"{magRounds}  +{s.ReserveMagazines}");
            }
            else
            {
                int curAmmo = s.AmmoInMag >= 0 ? s.AmmoInMag : s.Ammo;
                int totalAmmo = curAmmo * barrels;
                int totalInitial = s.InitialAmmo * barrels;
                _txtAmmo = LocalizationService.Catalog.ContainsKey("gunner.hud.ammo_fmt")
                    ? LocalizationService.TrFormat("gunner.hud.ammo_fmt", totalAmmo, totalInitial)
                    : string.Create(CultureInfo.InvariantCulture, $"{totalAmmo}/{totalInitial}");
            }
        }

        if (aiChanged)
        {
            string roeTxt = s.AiRoe == GunnerRoe.HoldFire ? _txtRoeHold : _txtRoeFire;
            string rangeTxt = s.AiRangeBand switch
            {
                GunnerRangeBand.Close => _txtRangeClose,
                GunnerRangeBand.Normal => _txtRangeNormal,
                _ => _txtRangeLong,
            };
            _txtAiStatus = $"{roeTxt}  ·  {rangeTxt}";
        }

        return true;
    }

    private void DrawSight(Control c)
    {
        if (!_state.Active || !_state.HudVisible)
        {
            return;
        }

        Vector2 size = c.Size;
        if (size.X < 64.0f || size.Y < 64.0f)
        {
            return;
        }

        // Legacy 2D arcade deflection crosshair + bore pip + arc bars ONLY when no hero 3D station exists.
        if (ShouldDrawFallback2dCrosshair(in _state))
        {
            DrawLegacyFallbackReticle(c, size);
        }

        // Compact station status plaque anchored top-left below compass (completely clear of top-right BombingHudStrip).
        DrawStationPlaqueAndBadges(c);
    }

    private void DrawLegacyFallbackReticle(Control c, Vector2 size)
    {
        Vector2 center = size * 0.5f;
        float minDim = Mathf.Min(size.X, size.Y);
        float ringScale = _state.IsZoomed ? 1.45f : 1.0f;

        float outerR = minDim * 0.075f * ringScale;
        float innerR = minDim * 0.032f * ringScale;
        c.DrawArc(center, outerR, 0.0f, Mathf.Tau, 48, SightAmberDim, 1.4f, true);
        if (_state.ComputingSight)
        {
            c.DrawArc(center, innerR, 0.0f, Mathf.Tau, 32, SightAmber, 1.3f, true);
        }

        float gap = _state.ComputingSight ? innerR * 0.45f : 7.0f;
        float arm = outerR * 1.18f;
        c.DrawLine(center + new Vector2(-arm, 0.0f), center + new Vector2(-gap, 0.0f), SightAmber, 1.6f, true);
        c.DrawLine(center + new Vector2(gap, 0.0f), center + new Vector2(arm, 0.0f), SightAmber, 1.6f, true);
        c.DrawLine(center + new Vector2(0.0f, -arm), center + new Vector2(0.0f, -gap), SightAmber, 1.6f, true);
        c.DrawLine(center + new Vector2(0.0f, gap), center + new Vector2(0.0f, arm), SightAmber, 1.6f, true);
        c.DrawCircle(center, 2.0f, SightAmber);

        if (_state.BoreOnScreen)
        {
            Vector2 bore = new(
                Mathf.Clamp(_state.BoreScreenX, 16.0f, size.X - 16.0f),
                Mathf.Clamp(_state.BoreScreenY, 16.0f, size.Y - 16.0f));
            float distPx = bore.DistanceTo(center);
            Color boreCol = _state.CrewState == GunnerState.Killed || _state.IsOccluded || _state.Ammo <= 0
                || _state.IsReloading || _state.IsOverheated
                ? BoreBlocked
                : (distPx < 10.0f ? BoreReady : BoreSlewing);

            float pipR = _state.IsFiring ? 7.5f : 6.0f;
            c.DrawArc(bore, pipR, 0.0f, Mathf.Tau, 24, boreCol, 1.8f, true);
            c.DrawCircle(bore, 1.8f, boreCol);
            if (_state.IsOccluded)
            {
                c.DrawLine(bore + new Vector2(-7.0f, -7.0f), bore + new Vector2(7.0f, 7.0f), BoreBlocked, 1.8f, true);
                c.DrawLine(bore + new Vector2(-7.0f, 7.0f), bore + new Vector2(7.0f, -7.0f), BoreBlocked, 1.8f, true);
            }
        }

        DrawArcBars(c, center, outerR);
    }

    private float MeasureTextWidth(string text, int fontSize) =>
        string.IsNullOrEmpty(text)
            ? 0.0f
            : _font.GetStringSize(text, HorizontalAlignment.Left, -1.0f, fontSize).X;

    private void DrawStationPlaqueAndBadges(Control c)
    {
        float scale = Mathf.Clamp(GameSettings.HudScale, 0.8f, 1.35f);
        float marginX = 18.0f;
        float topY = 74.0f;
        float pad = 10.0f * scale;
        int titleSize = Mathf.Max(11, Mathf.RoundToInt(13.0f * scale));
        int bodySize = Mathf.Max(10, Mathf.RoundToInt(11.0f * scale));
        int smallSize = Mathf.Max(9, Mathf.RoundToInt(9.5f * scale));

        float availViewportW = Mathf.Max(160.0f, c.Size.X - marginX * 2.0f);
        float maxPlaqueW = Mathf.Min(availViewportW, Mathf.Max(260.0f * scale, c.Size.X * 0.48f));
        float minBoxW = Mathf.Min((_state.IsObserverStation ? 276.0f : 316.0f) * scale, maxPlaqueW);

        float stationW = MeasureTextWidth(_txtStation, titleSize);
        float pillW = 0.0f;
        float heatBarW = 68.0f * scale;
        float ammoW = 0.0f;
        bool useTwoHintLines;
        float neededInnerW;
        bool isLiveWeapon = !_state.IsObserverStation && _state.IsWeaponOperating;
        string activeHintFull = isLiveWeapon ? _txtHintGunnerLive : _txtHintGunnerSafe;
        string activeHintLine1 = isLiveWeapon ? _txtHintGunnerLiveLine1 : _txtHintGunnerSafeLine1;
        string activeHintLine2 = isLiveWeapon ? _txtHintGunnerLiveLine2 : _txtHintGunnerSafeLine2;
        float dotReserve = 12.0f * scale;

        if (!_state.IsObserverStation)
        {
            float modeMaxW = Mathf.Max(
                Mathf.Max(MeasureTextWidth(_txtModeLiveTrack, smallSize), MeasureTextWidth(_txtModeLiveSight, smallSize)),
                MeasureTextWidth(_txtModeSafeCursor, smallSize));
            pillW = Mathf.Max(82.0f * scale, Mathf.Ceil(modeMaxW + dotReserve + 14.0f * scale));
            float row1W = stationW + 10.0f * scale + pillW;

            float weaponW = MeasureTextWidth(_txtWeapon, bodySize);
            ammoW = MeasureTextWidth(_txtAmmo, bodySize);
            float row2W = weaponW + (ammoW > 0.0f ? 14.0f * scale + ammoW : 0.0f);

            float aiW = MeasureTextWidth(_txtAiStatus, smallSize);
            float row3W = aiW + 12.0f * scale + heatBarW;

            useTwoHintLines = !string.IsNullOrEmpty(activeHintLine2);
            float hintW = useTwoHintLines
                ? Mathf.Max(
                    MeasureTextWidth(activeHintLine1, smallSize),
                    MeasureTextWidth(activeHintLine2, smallSize))
                : MeasureTextWidth(activeHintFull, smallSize);

            neededInnerW = Mathf.Max(Mathf.Max(row1W, row2W), Mathf.Max(row3W, hintW));
        }
        else
        {
            float obsPillTextW = MeasureTextWidth(_txtModeObserver, smallSize);
            pillW = Mathf.Max(74.0f * scale, Mathf.Ceil(obsPillTextW + dotReserve + 14.0f * scale));
            float row1W = stationW + 10.0f * scale + pillW;

            float singleObsW = MeasureTextWidth(_txtHintObserver, smallSize);
            bool fitsOneLine = singleObsW + pad * 2.0f + 4.0f * scale <= maxPlaqueW;
            useTwoHintLines = !fitsOneLine && !string.IsNullOrEmpty(_txtHintObserverLine2);
            float hintW = useTwoHintLines
                ? Mathf.Max(
                    MeasureTextWidth(_txtHintObserverLine1, smallSize),
                    MeasureTextWidth(_txtHintObserverLine2, smallSize))
                : singleObsW;
            neededInnerW = Mathf.Max(row1W, hintW);
        }

        float boxW = Mathf.Clamp(
            Mathf.Ceil(neededInnerW + pad * 2.0f + 6.0f * scale),
            minBoxW,
            maxPlaqueW);
        float boxH = _state.IsObserverStation
            ? (useTwoHintLines ? 58.0f : 46.0f) * scale
            : (useTwoHintLines ? 92.0f : 80.0f) * scale;
        var plaque = new Rect2(marginX, topY, boxW, boxH);
        float innerW = Mathf.Max(40.0f, boxW - pad * 2.0f);

        Color modeAccent = _state.IsObserverStation
            ? _panelBorder
            : (isLiveWeapon ? _liveAccent : _safeAccent);
        Color plaqueBorder = _state.IsObserverStation
            ? _panelBorder
            : (isLiveWeapon ? (_state.IsFiring ? _liveAccent : _liveAccent.Lerp(_panelBorder, 0.35f)) : _safeAccent);
        float plaqueBorderWidth = !_state.IsObserverStation && (!isLiveWeapon || _state.IsFiring) ? 1.7f : 1.3f;

        c.DrawRect(plaque, _panelBg, filled: true);
        c.DrawRect(plaque, plaqueBorder, filled: false, width: plaqueBorderWidth);
        // High-contrast vertical mode stripe on left edge: solid amber = weapon live, cyan = safe select.
        c.DrawRect(new Rect2(plaque.Position.X, plaque.Position.Y, 3.5f * scale, plaque.Size.Y), modeAccent, filled: true);

        // Row 1: Localized station name + dual-coded mode badge pill (shape + color + text).
        c.DrawString(
            _font,
            new Vector2(plaque.Position.X + pad + 2.0f * scale, plaque.Position.Y + 17.0f * scale),
            _txtStation,
            HorizontalAlignment.Left,
            Mathf.Max(40.0f, innerW - pillW - 8.0f * scale),
            titleSize,
            _textPrimary);

        string modeTxt = _state.IsObserverStation
            ? _txtModeObserver
            : (isLiveWeapon
                ? (_state.IsZoomed ? _txtModeLiveSight : _txtModeLiveTrack)
                : _txtModeSafeCursor);
        Color pillBg = _state.IsObserverStation
            ? ModeObsBg
            : (isLiveWeapon ? (_state.IsZoomed ? ModeAdsBg : ModeTrackBg) : ModeSafeBg);
        Color pillBorder = _state.IsObserverStation ? _panelBorder : modeAccent;
        Color pillFg = _state.IsObserverStation ? _textMuted : modeAccent;

        var pillRect = new Rect2(
            plaque.End.X - pad - pillW,
            plaque.Position.Y + 5.0f * scale,
            pillW,
            17.0f * scale);
        c.DrawRect(pillRect, pillBg, filled: true);
        c.DrawRect(pillRect, pillBorder, filled: false, width: 1.15f);

        Vector2 indicatorCenter = new(pillRect.Position.X + 8.5f * scale, pillRect.Position.Y + pillRect.Size.Y * 0.5f);
        float dotR = 3.7f * scale;
        if (isLiveWeapon)
        {
            c.DrawCircle(indicatorCenter, dotR, pillFg);
        }
        else
        {
            c.DrawArc(indicatorCenter, dotR, 0.0f, Mathf.Tau, 20, pillFg, 1.55f, true);
        }

        c.DrawString(
            _font,
            new Vector2(pillRect.Position.X + dotReserve + 3.0f * scale, pillRect.Position.Y + 12.5f * scale),
            modeTxt,
            HorizontalAlignment.Left,
            Mathf.Max(20.0f, pillW - dotReserve - 6.0f * scale),
            smallSize,
            pillFg);

        if (!_state.IsObserverStation)
        {
            // Row 2: Weapon name (left) and magazine/belt ammo (right).
            float row2Y = plaque.Position.Y + 35.0f * scale;
            float weaponMaxW = Mathf.Max(40.0f, innerW - (ammoW > 0.0f ? ammoW + 8.0f * scale : 0.0f));
            c.DrawString(
                _font,
                new Vector2(plaque.Position.X + pad + 2.0f * scale, row2Y),
                _txtWeapon,
                HorizontalAlignment.Left,
                weaponMaxW,
                bodySize,
                _textMuted);

            bool lowAmmo = _state.Ammo <= 0
                || (_state.FeedKind == GunFeedKind.Drum && _state.AmmoInMag == 0)
                || (_state.Ammo * 5 < Math.Max(1, _state.InitialAmmo));
            Color ammoCol = _state.Ammo <= 0 ? BoreBlocked : (lowAmmo ? _liveAccent : _textPrimary);
            c.DrawString(
                _font,
                new Vector2(plaque.Position.X + pad, row2Y),
                _txtAmmo,
                HorizontalAlignment.Right,
                innerW,
                bodySize,
                ammoCol);

            // Row 3: AI ROE / Range status + subtle barrel thermal gauge.
            float row3Y = plaque.Position.Y + 52.0f * scale;
            Color aiCol = _state.AiRoe == GunnerRoe.HoldFire ? RoeHoldCol : _textMuted;
            c.DrawString(
                _font,
                new Vector2(plaque.Position.X + pad + 2.0f * scale, row3Y),
                _txtAiStatus,
                HorizontalAlignment.Left,
                Mathf.Max(40.0f, innerW - heatBarW - 10.0f * scale),
                smallSize,
                aiCol);

            float heatNorm = Mathf.Clamp(_state.BarrelHeat, 0.0f, 1.0f);
            var heatRect = new Rect2(
                plaque.End.X - pad - heatBarW,
                row3Y - 7.5f * scale,
                heatBarW,
                5.5f * scale);
            c.DrawRect(heatRect, BarTrackBg, filled: true);
            if (heatNorm > 0.01f)
            {
                Color heatCol = _state.IsOverheated || heatNorm >= 0.85f
                    ? HeatHot
                    : HeatWarm.Lerp(HeatHot, Mathf.Clamp((heatNorm - 0.35f) / 0.55f, 0.0f, 1.0f));
                c.DrawRect(new Rect2(heatRect.Position, new Vector2(heatRect.Size.X * heatNorm, heatRect.Size.Y)), heatCol, filled: true);
            }
            c.DrawRect(heatRect, _panelBorder, filled: false, width: 0.9f);

            // Row 4: Mode-specific localized controls hint (wrapped cleanly onto 2 balanced lines so zero text clips).
            if (useTwoHintLines)
            {
                c.DrawString(
                    _font,
                    new Vector2(plaque.Position.X + pad + 2.0f * scale, plaque.Position.Y + 69.0f * scale),
                    activeHintLine1,
                    HorizontalAlignment.Left,
                    innerW - 2.0f * scale,
                    smallSize,
                    isLiveWeapon ? _textMuted : _safeAccent.Lerp(_textPrimary, 0.45f));
                c.DrawString(
                    _font,
                    new Vector2(plaque.Position.X + pad + 2.0f * scale, plaque.Position.Y + 82.0f * scale),
                    activeHintLine2,
                    HorizontalAlignment.Left,
                    innerW - 2.0f * scale,
                    smallSize,
                    isLiveWeapon ? _textMuted : _safeAccent.Lerp(_textPrimary, 0.45f));
            }
            else
            {
                c.DrawString(
                    _font,
                    new Vector2(plaque.Position.X + pad + 2.0f * scale, plaque.Position.Y + 70.0f * scale),
                    activeHintFull,
                    HorizontalAlignment.Left,
                    innerW - 2.0f * scale,
                    smallSize,
                    isLiveWeapon ? _textMuted : _safeAccent.Lerp(_textPrimary, 0.45f));
            }
        }
        else if (useTwoHintLines)
        {
            c.DrawString(
                _font,
                new Vector2(plaque.Position.X + pad + 2.0f * scale, plaque.Position.Y + 35.0f * scale),
                _txtHintObserverLine1,
                HorizontalAlignment.Left,
                innerW - 2.0f * scale,
                smallSize,
                _textMuted);
            c.DrawString(
                _font,
                new Vector2(plaque.Position.X + pad + 2.0f * scale, plaque.Position.Y + 48.0f * scale),
                _txtHintObserverLine2,
                HorizontalAlignment.Left,
                innerW - 2.0f * scale,
                smallSize,
                _textMuted);
        }
        else
        {
            c.DrawString(
                _font,
                new Vector2(plaque.Position.X + pad + 2.0f * scale, plaque.Position.Y + 36.0f * scale),
                _txtHintObserver,
                HorizontalAlignment.Left,
                innerW - 2.0f * scale,
                smallSize,
                _textMuted);
        }

        // Diegetic HUD-gated status badges stacked cleanly beneath the top-left plaque
        // so the center 3D gunsight / iron sight aperture remains 100% unobstructed.
        float badgeY = plaque.End.Y + 6.0f * scale;
        float badgeStep = 26.0f * scale;

        if (!_state.IsObserverStation && !isLiveWeapon)
        {
            DrawLeftBadge(
                c, marginX, badgeY, boxW, maxPlaqueW, scale,
                _txtWeaponsSafeBanner, _safeAccent.Lerp(_textPrimary, 0.35f), SafeBannerBg, _safeAccent,
                -1.0f, _safeAccent);
            badgeY += badgeStep;
        }

        if (_state.CrewState == GunnerState.Killed)
        {
            DrawLeftBadge(c, marginX, badgeY, boxW, maxPlaqueW, scale, _txtCrewKia, TextPrimary, WarnBg, BoreBlocked, -1.0f, BoreBlocked);
            badgeY += badgeStep;
        }
        else if (_state.CrewState == GunnerState.Wounded)
        {
            DrawLeftBadge(c, marginX, badgeY, boxW, maxPlaqueW, scale, _txtCrewWounded, SightAmber, AmberBg, SightAmber, -1.0f, SightAmber);
            badgeY += badgeStep;
        }

        if (!_state.IsObserverStation && _state.IsOverheated)
        {
            DrawLeftBadge(
                c, marginX, badgeY, boxW, maxPlaqueW, scale, _txtOverheat, TextPrimary, WarnBg, HeatHot,
                Mathf.Clamp(_state.BarrelHeat, 0.0f, 1.0f), HeatHot);
            badgeY += badgeStep;
        }

        if (!_state.IsObserverStation && _state.IsReloading)
        {
            DrawLeftBadge(
                c, marginX, badgeY, boxW, maxPlaqueW, scale, _txtReloading, TextPrimary, AmberBg, SightAmber,
                Mathf.Clamp(_state.ReloadProgress, 0.0f, 1.0f), SightAmber);
            badgeY += badgeStep;
        }

        if (!_state.IsObserverStation && (_state.IsOccluded || _state.TriggerBlockedByCutout))
        {
            Color border = _state.TriggerBlockedByCutout ? BoreBlocked : SightAmber;
            Color bg = _state.TriggerBlockedByCutout ? WarnBg : AmberBg;
            DrawLeftBadge(c, marginX, badgeY, boxW, maxPlaqueW, scale, _txtCutout, TextPrimary, bg, border, -1.0f, border);
        }
    }

    private void DrawLeftBadge(
        Control c,
        float x,
        float y,
        float minW,
        float maxW,
        float scale,
        string text,
        Color fg,
        Color bg,
        Color border,
        float progressNorm,
        Color progressCol)
    {
        if (string.IsNullOrEmpty(text))
        {
            return;
        }

        int fontSize = Mathf.Max(10, Mathf.RoundToInt(11.0f * scale));
        float pad = 10.0f * scale;
        bool hasBar = progressNorm >= 0.0f;
        float barW = hasBar ? 86.0f * scale : 0.0f;
        float textW = MeasureTextWidth(text, fontSize);
        float neededW = Mathf.Ceil(textW + pad * 2.0f + (hasBar ? barW + 10.0f * scale : 0.0f) + 4.0f * scale);
        float w = Mathf.Clamp(Mathf.Max(minW, neededW), minW, Mathf.Max(minW, maxW));

        float h = 21.0f * scale;
        var rect = new Rect2(x, y, w, h);
        c.DrawRect(rect, bg, filled: true);
        c.DrawRect(rect, border, filled: false, width: 1.3f);

        c.DrawString(
            _font,
            new Vector2(rect.Position.X + pad, rect.Position.Y + 14.5f * scale),
            text,
            HorizontalAlignment.Left,
            Mathf.Max(40.0f, w - pad * 2.0f - barW - (hasBar ? 8.0f * scale : 0.0f)),
            fontSize,
            fg);

        if (hasBar)
        {
            var barRect = new Rect2(
                rect.End.X - pad - barW,
                rect.Position.Y + 7.0f * scale,
                barW,
                7.0f * scale);
            c.DrawRect(barRect, BarTrackBg, filled: true);
            if (progressNorm > 0.005f)
            {
                c.DrawRect(
                    new Rect2(barRect.Position, new Vector2(barRect.Size.X * progressNorm, barRect.Size.Y)),
                    progressCol,
                    filled: true);
            }
            c.DrawRect(barRect, border, filled: false, width: 0.9f);
        }
    }

    private void DrawArcBars(Control c, Vector2 center, float outerR)
    {
        float barW = Mathf.Max(110.0f, outerR * 1.9f);
        float barY = center.Y + outerR + 14.0f;
        var azRect = new Rect2(center.X - barW * 0.5f, barY, barW, 5.0f);
        c.DrawRect(azRect, PanelBg, filled: true);
        c.DrawRect(azRect, PanelBorder, filled: false, width: 1.0f);

        float azNorm = 0.5f;
        if (_state.IsFull360)
        {
            azNorm = (float)((_state.AzimuthDeg + 180.0) / 360.0);
        }
        else if (_state.AzimuthHalfSpanDeg > 1e-3)
        {
            double diff = _state.AzimuthDeg - _state.AzimuthCenterDeg;
            while (diff > 180.0) diff -= 360.0;
            while (diff < -180.0) diff += 360.0;
            azNorm = (float)System.Math.Clamp(0.5 + diff / (2.0 * _state.AzimuthHalfSpanDeg), 0.0, 1.0);
        }

        float azX = azRect.Position.X + azNorm * azRect.Size.X;
        c.DrawRect(new Rect2(azX - 2.5f, azRect.Position.Y - 1.5f, 5.0f, 8.0f), SightAmber, filled: true);

        float barH = Mathf.Max(80.0f, outerR * 1.6f);
        float barX = center.X + outerR + 14.0f;
        var elRect = new Rect2(barX, center.Y - barH * 0.5f, 5.0f, barH);
        c.DrawRect(elRect, PanelBg, filled: true);
        c.DrawRect(elRect, PanelBorder, filled: false, width: 1.0f);

        double elSpan = System.Math.Max(1.0, _state.ElevationMaxDeg - _state.ElevationMinDeg);
        float elNorm = (float)System.Math.Clamp((_state.ElevationDeg - _state.ElevationMinDeg) / elSpan, 0.0, 1.0);
        float elY = elRect.End.Y - elNorm * elRect.Size.Y;
        c.DrawRect(new Rect2(elRect.Position.X - 1.5f, elY - 2.5f, 8.0f, 5.0f), SightAmber, filled: true);
    }

    private static string ResolveLocalizedStationName(string mountName, string explicitDisplayKey)
    {
        if (!string.IsNullOrWhiteSpace(explicitDisplayKey)
            && LocalizationService.Catalog.ContainsKey(explicitDisplayKey))
        {
            return LocalizationService.Tr(explicitDisplayKey);
        }

        if (!string.IsNullOrWhiteSpace(mountName))
        {
            string key = $"crew.station.{mountName}";
            if (LocalizationService.Catalog.ContainsKey(key))
            {
                return LocalizationService.Tr(key);
            }
        }

        return FormatMountName(mountName);
    }

    private static string FormatMountName(string name)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            return "GUNNER";
        }

        return name.Replace('_', ' ').ToUpperInvariant();
    }
}
