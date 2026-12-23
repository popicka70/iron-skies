using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Combat;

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
    bool ComputingSight);

/// <summary>
/// Period-authentic WW2 defensive machine gunner ring-and-bead / reflector sight overlay.
/// Renders zero-allocation Canvas2D mouse aim crosshair, live slewing barrel bore pip,
/// traverse/elevation arc limits, own-airframe interrupter cutout warning, and station readout.
/// </summary>
public sealed partial class GunnerSightOverlay : CanvasLayer
{
    private static readonly Color SightAmber = new(0.98f, 0.84f, 0.36f, 0.86f);
    private static readonly Color SightAmberDim = new(0.96f, 0.82f, 0.36f, 0.42f);
    private static readonly Color BoreReady = new(0.38f, 0.96f, 0.52f, 0.92f);
    private static readonly Color BoreSlewing = new(0.98f, 0.78f, 0.28f, 0.88f);
    private static readonly Color BoreBlocked = new(0.98f, 0.28f, 0.22f, 0.95f);
    private static readonly Color PanelBg = new(0.035f, 0.045f, 0.040f, 0.84f);
    private static readonly Color PanelBorder = new(0.42f, 0.44f, 0.36f, 0.88f);
    private static readonly Color TextPrimary = new(0.95f, 0.94f, 0.86f, 0.96f);
    private static readonly Color TextMuted = new(0.76f, 0.78f, 0.72f, 0.88f);
    private static readonly Color WarnBg = new(0.56f, 0.14f, 0.08f, 0.92f);

    private SightCanvas _canvas = null!;
    private Font _font = null!;
    private GunnerSightOverlayState _state;
    private bool _hasSnapshot;

    private int _qMountIndex = -1;
    private int _qMountCount;
    private int _qAmmo;
    private int _qInitialAmmo;
    private int _qGunCount;
    private int _qAz;
    private int _qEl;
    private int _qBoreX;
    private int _qBoreY;
    private int _qFlags;
    private GunnerState _qCrew;
    private string _qMountName = string.Empty;
    private string _qGunName = string.Empty;
    private string _qLang = string.Empty;

    private string _txtStation = string.Empty;
    private string _txtWeapon = string.Empty;
    private string _txtAmmo = string.Empty;
    private string _txtInterrupter = "AIRFRAME CUTOUT";
    private string _txtCrewWounded = "WOUNDED";
    private string _txtCrewKilled = "KILLED";
    private string _txtControlsHint = "LMB Fire · RMB Zoom · Wheel Switch · F7 Exit";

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
        if (!state.Active)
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
        if (Visible && _state.Active)
        {
            RefreshCacheIfDirty(in _state);
            _canvas?.QueueRedraw();
        }
    }

    private void RefreshLocalizedConstants()
    {
        _qLang = LocalizationService.CurrentLanguage;
        _txtInterrupter = TrOrDefault("gunner.hud.interrupter", "AIRFRAME CUTOUT");
        _txtCrewWounded = TrOrDefault("gunner.hud.crew_wounded", "WOUNDED");
        _txtCrewKilled = TrOrDefault("gunner.hud.crew_killed", "KILLED");
        _txtControlsHint = TrOrDefault("gunner.hud.controls_hint", "LMB Fire · RMB Zoom · Wheel Switch · F7 Exit");
    }

    private static string TrOrDefault(string key, string fallback) =>
        LocalizationService.Catalog.ContainsKey(key) ? LocalizationService.Tr(key) : fallback;

    private bool RefreshCacheIfDirty(in GunnerSightOverlayState s)
    {
        int qAz = (int)System.Math.Round(s.AzimuthDeg * 2.0);
        int qEl = (int)System.Math.Round(s.ElevationDeg * 2.0);
        int qBoreX = s.BoreOnScreen ? (int)System.Math.Round(s.BoreScreenX) : int.MinValue;
        int qBoreY = s.BoreOnScreen ? (int)System.Math.Round(s.BoreScreenY) : int.MinValue;
        int qFlags = (s.IsOccluded ? 1 : 0)
            | (s.IsZoomed ? 2 : 0)
            | (s.IsFiring ? 4 : 0)
            | (s.BoreOnScreen ? 8 : 0)
            | (s.ComputingSight ? 16 : 0);
        string mount = s.MountName ?? string.Empty;
        string gun = s.GunName ?? string.Empty;
        string lang = LocalizationService.CurrentLanguage;

        if (_hasSnapshot
            && _qMountIndex == s.MountIndex
            && _qMountCount == s.MountCount
            && _qAmmo == s.Ammo
            && _qInitialAmmo == s.InitialAmmo
            && _qGunCount == s.GunCount
            && _qAz == qAz
            && _qEl == qEl
            && _qBoreX == qBoreX
            && _qBoreY == qBoreY
            && _qFlags == qFlags
            && _qCrew == s.CrewState
            && string.Equals(_qMountName, mount, StringComparison.Ordinal)
            && string.Equals(_qGunName, gun, StringComparison.Ordinal)
            && string.Equals(_qLang, lang, StringComparison.Ordinal))
        {
            return false;
        }

        bool stationChanged = !_hasSnapshot
            || _qMountIndex != s.MountIndex
            || _qMountCount != s.MountCount
            || _qGunCount != s.GunCount
            || !string.Equals(_qMountName, mount, StringComparison.Ordinal)
            || !string.Equals(_qGunName, gun, StringComparison.Ordinal)
            || !string.Equals(_qLang, lang, StringComparison.Ordinal);
        bool ammoChanged = !_hasSnapshot || _qAmmo != s.Ammo || _qInitialAmmo != s.InitialAmmo;

        _hasSnapshot = true;
        _qMountIndex = s.MountIndex;
        _qMountCount = s.MountCount;
        _qAmmo = s.Ammo;
        _qInitialAmmo = s.InitialAmmo;
        _qGunCount = s.GunCount;
        _qAz = qAz;
        _qEl = qEl;
        _qBoreX = qBoreX;
        _qBoreY = qBoreY;
        _qFlags = qFlags;
        _qCrew = s.CrewState;
        _qMountName = mount;
        _qGunName = gun;
        _qLang = lang;

        if (stationChanged)
        {
            string prettyName = FormatMountName(mount);
            _txtStation = LocalizationService.Catalog.ContainsKey("gunner.hud.station_fmt")
                ? LocalizationService.TrFormat("gunner.hud.station_fmt", prettyName, s.MountIndex + 1, s.MountCount)
                : $"{prettyName} ({s.MountIndex + 1}/{s.MountCount})";
            _txtWeapon = s.GunCount > 1
                ? $"{s.GunCount}x {gun}"
                : gun;
        }

        if (ammoChanged)
        {
            int totalAmmo = s.Ammo * Math.Max(1, s.GunCount);
            int totalInitial = s.InitialAmmo * Math.Max(1, s.GunCount);
            _txtAmmo = LocalizationService.Catalog.ContainsKey("gunner.hud.ammo_fmt")
                ? LocalizationService.TrFormat("gunner.hud.ammo_fmt", totalAmmo, totalInitial)
                : $"{totalAmmo}/{totalInitial}";
        }

        return true;
    }

    private void DrawSight(Control c)
    {
        if (!_state.Active)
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
        float ringScale = _state.IsZoomed ? 1.45f : 1.0f;

        // Outer deflection lead ring (WW2 ring-and-bead / N-6A / K-series reflector).
        float outerR = minDim * 0.075f * ringScale;
        float innerR = minDim * 0.032f * ringScale;
        c.DrawArc(center, outerR, 0.0f, Mathf.Tau, 48, SightAmberDim, 1.4f, true);
        if (_state.ComputingSight)
        {
            c.DrawArc(center, innerR, 0.0f, Mathf.Tau, 32, SightAmber, 1.3f, true);
        }

        // Open crosshairs centered on mouse aim direction.
        float gap = _state.ComputingSight ? innerR * 0.45f : 7.0f;
        float arm = outerR * 1.18f;
        c.DrawLine(center + new Vector2(-arm, 0.0f), center + new Vector2(-gap, 0.0f), SightAmber, 1.6f, true);
        c.DrawLine(center + new Vector2(gap, 0.0f), center + new Vector2(arm, 0.0f), SightAmber, 1.6f, true);
        c.DrawLine(center + new Vector2(0.0f, -arm), center + new Vector2(0.0f, -gap), SightAmber, 1.6f, true);
        c.DrawLine(center + new Vector2(0.0f, gap), center + new Vector2(0.0f, arm), SightAmber, 1.6f, true);
        c.DrawCircle(center, 2.0f, SightAmber);

        // Live projected physical gun bore indicator (slews at real traverse/elevation rate).
        if (_state.BoreOnScreen)
        {
            Vector2 bore = new(
                Mathf.Clamp(_state.BoreScreenX, 16.0f, size.X - 16.0f),
                Mathf.Clamp(_state.BoreScreenY, 16.0f, size.Y - 16.0f));
            float distPx = bore.DistanceTo(center);
            Color boreCol = _state.CrewState == GunnerState.Killed || _state.IsOccluded || _state.Ammo <= 0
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

        // Compact azimuth / elevation mechanical arc indicators near bottom-right of sight.
        DrawArcBars(c, center, outerR);

        // Warning badges (airframe interrupter cutout or wounded/killed gunner).
        float warnY = center.Y + outerR + 34.0f;
        if (_state.CrewState == GunnerState.Killed)
        {
            DrawBadge(c, new Vector2(center.X, warnY), _txtCrewKilled, TextPrimary, WarnBg, BoreBlocked);
            warnY += 26.0f;
        }
        else if (_state.CrewState == GunnerState.Wounded)
        {
            DrawBadge(c, new Vector2(center.X, warnY), _txtCrewWounded, SightAmber, PanelBg, SightAmber);
            warnY += 26.0f;
        }

        if (_state.IsOccluded)
        {
            DrawBadge(c, new Vector2(center.X, warnY), _txtInterrupter, TextPrimary, WarnBg, BoreBlocked);
        }

        // Station plaque at top-right below compass strip.
        const float boxW = 228.0f;
        const float boxH = 58.0f;
        var plaque = new Rect2(size.X - boxW - 18.0f, 74.0f, boxW, boxH);
        c.DrawRect(plaque, PanelBg, filled: true);
        c.DrawRect(plaque, _state.IsFiring ? SightAmber : PanelBorder, filled: false, width: 1.3f);
        c.DrawString(_font, new Vector2(plaque.Position.X + 10.0f, plaque.Position.Y + 18.0f), _txtStation, HorizontalAlignment.Left, boxW - 20.0f, 13, TextPrimary);
        c.DrawString(_font, new Vector2(plaque.Position.X + 10.0f, plaque.Position.Y + 36.0f), _txtWeapon, HorizontalAlignment.Left, boxW - 96.0f, 11, TextMuted);
        Color ammoCol = _state.Ammo <= 0 ? BoreBlocked : (_state.Ammo * 5 < Math.Max(1, _state.InitialAmmo) ? SightAmber : TextPrimary);
        c.DrawString(_font, new Vector2(plaque.Position.X + 10.0f, plaque.Position.Y + 36.0f), _txtAmmo, HorizontalAlignment.Right, boxW - 20.0f, 12, ammoCol);
        c.DrawString(_font, new Vector2(plaque.Position.X + 10.0f, plaque.Position.Y + 51.0f), _txtControlsHint, HorizontalAlignment.Left, boxW - 20.0f, 9, TextMuted);
    }

    private void DrawArcBars(Control c, Vector2 center, float outerR)
    {
        // Horizontal traverse bar below sight ring.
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

        // Vertical elevation bar to the right of the sight ring.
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

    private void DrawBadge(Control c, Vector2 center, string text, Color fg, Color bg, Color border)
    {
        if (string.IsNullOrEmpty(text))
        {
            return;
        }

        Vector2 sz = _font.GetStringSize(text, HorizontalAlignment.Left, -1.0f, 12);
        var rect = new Rect2(center.X - sz.X * 0.5f - 10.0f, center.Y - 11.0f, sz.X + 20.0f, 22.0f);
        c.DrawRect(rect, bg, filled: true);
        c.DrawRect(rect, border, filled: false, width: 1.3f);
        c.DrawString(_font, new Vector2(rect.Position.X + 10.0f, rect.Position.Y + 15.0f), text, HorizontalAlignment.Left, -1.0f, 12, fg);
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
