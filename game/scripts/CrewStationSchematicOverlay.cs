using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Bottom-right compact, zero-allocation tactical Crew Station Schematic (Spec 0095 / ADR-0046 /
/// ADR-0064 / Spec 0131). Always visible in non-pilot stations (calm opacity in live weapon mode,
/// full bright interactive clarity in safe station-select mode) and auto-flashes for <c>3.5 s</c>
/// or pins on demand in Pilot seat. Renders a vector top-down own-aircraft planform silhouette,
/// clickable mode status/toggle bar, and clickable numbered station nodes (<c>1</c> Pilot,
/// <c>2</c> Bombardier, <c>3..0</c> Gunners/Observers) showing active selection, AI crew health /
/// cutout / reloading / overheat status, compact ammo bars, and AI-firing pulses. Absorbs all
/// pointer clicks inside its panel bounds so clicking any position never fires weapons.
/// Strictly own-crew status &amp; station selection only — ZERO enemy radar markers.
/// </summary>
public sealed partial class CrewStationSchematicOverlay : Control
{
    public const double AutoFlashDurationSeconds = 3.5;

    private const float BaseWidth = 224.0f;
    private const float BaseHeight = 264.0f;
    private const float MarginRightPx = 18.0f;
    private const float MarginBottomPx = 36.0f;
    private const float HeaderHeight = 24.0f;
    private const float ModeBarTop = 27.0f;
    private const float ModeBarHeight = 22.0f;
    private const float PlotTopY = ModeBarTop + ModeBarHeight + 5.0f;
    private const float FooterHeight = 24.0f;
    private const float PlanformPadX = 18.0f;
    private const float PlanformPadBottom = 6.0f;
    private const float NodeRadius = 10.0f;
    private const float HitRadiusSq = 16.0f * 16.0f;
    private const float FirePulseDurationSec = 0.45f;
    private const float FadeOutWindowSec = 0.40f;
    private const float LiveIdleAlpha = 0.78f;
    private const float NonGunnerIdleAlpha = 0.86f;
    private const int MaxStations = 16;

    private static readonly string[] StationKeyLabels =
        ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "11", "12", "13", "14", "15", "16"];

    private enum NodeStatus : byte
    {
        AiReady = 0,
        Active = 1,
        Amber = 2,
        Incapacitated = 3,
    }

    private struct StationSlot
    {
        public Vector2 Center;
        public int LinkedMountIndex;
        public CrewStationKind Kind;
        public NodeStatus Status;
        public float AmmoFraction;
        public float ReloadProgress;
        public bool IsReloading;
        public bool IsCutout;
        public bool IsOverheated;
        public float FirePulseRemaining;
        public int LastFiredCount;
        public bool HasFiredInit;
    }

    /// <summary>Emitted on any LMB press inside the schematic bounds (before station/mode callbacks) to latch weapon fire.</summary>
    public event Action? PointerInteractionStarted;

    /// <summary>Emitted when the player clicks a numbered station node (0-based <see cref="CrewManifest"/> index).</summary>
    public event Action<int>? StationClicked;

    /// <summary>Emitted when the player clicks the mode status/toggle bar.</summary>
    public event Action? ModeButtonClicked;

    private Font _font = null!;
    private CrewManifest? _manifest;
    private int _stationCount;
    private int _engineCount = 2;
    private int _activeStationIndex = -1;
    private int _hoveredStationIndex = -1;
    private bool _hoveredModeButton;
    private bool _pointerInside;
    private bool _isPinned;
    private bool _alwaysVisibleInStation;
    private bool _inGunnerStation;
    private CrewControlMode _controlMode = CrewControlMode.StationSelect;
    private string _modeKeyLabel = "~";
    private double _autoFlashRemaining;

    private readonly StationSlot[] _slots = new StationSlot[MaxStations];
    private readonly string[] _stationNames = new string[MaxStations];
    private readonly Vector2[] _fuselagePoly = new Vector2[10];
    private readonly Vector2[] _wingPoly = new Vector2[8];
    private readonly Vector2[] _tailPoly = new Vector2[6];
    private readonly Rect2[] _nacelleRects = new Rect2[4];
    private Rect2 _noseNacelleRect;
    private Rect2 _modeButtonRect;
    private bool _silhouetteBuilt;

    private Color _bgColor = new(0.032f, 0.044f, 0.042f, 0.84f);
    private Color _borderColor = new(0.36f, 0.42f, 0.35f, 0.88f);
    private Color _silhouetteFill = new(0.24f, 0.29f, 0.26f, 0.30f);
    private Color _silhouetteStroke = new(0.56f, 0.64f, 0.56f, 0.68f);
    private Color _textPrimary = new(0.94f, 0.94f, 0.86f, 0.96f);
    private Color _textMuted = new(0.72f, 0.76f, 0.70f, 0.86f);
    private Color _activeGold = new(0.96f, 0.81f, 0.28f, 0.98f);
    private Color _aiGreen = new(0.28f, 0.78f, 0.44f, 0.94f);
    private Color _warnAmber = new(0.95f, 0.64f, 0.18f, 0.96f);
    private Color _kiaRed = new(0.88f, 0.24f, 0.19f, 0.96f);
    private Color _safeAccent = new(0.36f, 0.80f, 0.98f, 0.96f);
    private Color _safeFill = new(0.08f, 0.18f, 0.24f, 0.92f);
    private Color _safeHoverFill = new(0.14f, 0.28f, 0.36f, 0.96f);
    private Color _liveFill = new(0.22f, 0.17f, 0.05f, 0.92f);
    private Color _nodeDarkText = new(0.05f, 0.06f, 0.05f, 0.98f);

    private string _txtTitle = "CREW STATIONS";
    private string _txtReloading = "RELOADING";
    private string _txtCutout = "AIRFRAME CUTOUT";
    private string _txtOverheat = "BARREL OVERHEAT";
    private string _txtKia = "CREW INCAPACITATED";
    private string _txtWeaponLive = "WEAPON LIVE";
    private string _txtOperateWeapon = "SAFE · OPERATE";
    private string _txtSelectSafe = "SELECT POSITION";
    private string _txtClickHint = "CLICK";

    private ColorVisionMode _qColorVision;
    private bool _qHighContrast;
    private bool _accessibilityInit;
    private Vector2 _lastViewport;
    private float _lastHudScale = -1.0f;
    private float _lastAlpha = -1.0f;

    /// <summary>True when explicitly pinned open via <c>~</c> or <c>Ctrl+C</c>.</summary>
    public bool IsPinned => _isPinned;

    /// <summary>True while inside the <c>3.5 s</c> station-switch auto-flash window.</summary>
    public bool IsAutoFlashActive => _autoFlashRemaining > 0.0;

    /// <summary>True while either pinned, always-visible in non-pilot station, or auto-flashing.</summary>
    public bool IsShowing => _isPinned || _alwaysVisibleInStation || _autoFlashRemaining > 0.0;

    /// <summary>True while visible with an uncaptured pointer inside the schematic panel bounds.</summary>
    public bool IsPointerInside => Visible && _pointerInside;

    public override void _Ready()
    {
        Name = "CrewStationSchematicOverlay";
        _font = ThemeDB.FallbackFont;
        CustomMinimumSize = new Vector2(BaseWidth, BaseHeight);
        Size = new Vector2(BaseWidth, BaseHeight);
        MouseFilter = MouseFilterEnum.Ignore;
        Visible = false;
        SetProcess(false);

        _modeButtonRect = new Rect2(8.0f, ModeBarTop, BaseWidth - 16.0f, ModeBarHeight);
        BuildVectorSilhouette();
        LocalizationService.LanguageChanged += OnLanguageChanged;
        RefreshLocalizedText();
    }

    public override void _ExitTree()
    {
        LocalizationService.LanguageChanged -= OnLanguageChanged;
    }

    public override void _Notification(int what)
    {
        if (what == NotificationMouseExit && (_pointerInside || _hoveredStationIndex >= 0 || _hoveredModeButton))
        {
            _pointerInside = false;
            _hoveredStationIndex = -1;
            _hoveredModeButton = false;
            MouseDefaultCursorShape = CursorShape.Arrow;
            QueueRedraw();
        }
    }

    /// <summary>Binds the schematic layout to an aircraft's <see cref="CrewManifest"/> (call on spawn).</summary>
    public void Configure(CrewManifest? manifest)
    {
        _manifest = manifest;
        _hoveredStationIndex = -1;
        _hoveredModeButton = false;
        _pointerInside = false;
        _activeStationIndex = 0;

        if (manifest is null || manifest.StationCount == 0)
        {
            _stationCount = 0;
            HideImmediate();
            return;
        }

        _engineCount = InferEngineCount(manifest.AircraftId);
        _stationCount = Math.Min(manifest.StationCount, MaxStations);

        float plotX = PlanformPadX;
        float plotY = PlotTopY;
        float plotW = BaseWidth - PlanformPadX * 2.0f;
        float plotH = BaseHeight - PlotTopY - FooterHeight - PlanformPadBottom;

        for (int i = 0; i < _stationCount; i++)
        {
            CrewStationDefinition def = manifest[i];
            float cx = plotX + (float)def.PlanformNormPos.X * plotW;
            float cy = plotY + (float)def.PlanformNormPos.Y * plotH;
            _slots[i] = new StationSlot
            {
                Center = ClampToPlot(new Vector2(cx, cy), plotX, plotY, plotW, plotH),
                LinkedMountIndex = def.LinkedMountIndex,
                Kind = def.Kind,
                Status = NodeStatus.AiReady,
                AmmoFraction = 1.0f,
                HasFiredInit = false,
            };
        }

        // Deterministic zero-alloc minimum-distance separation pass enforcing >= 2.55 * NodeRadius
        // clearance (covering active/hover rings and gunner ammo bars) across dense multi-crew
        // layouts such as the 11-station B-17G nose cluster (1/2/3/6 and 7/11).
        const float minDist = NodeRadius * 2.55f;
        const float minDistSq = minDist * minDist;
        const int maxPasses = 16;
        for (int pass = 0; pass < maxPasses; pass++)
        {
            bool moved = false;
            for (int a = 0; a < _stationCount; a++)
            {
                for (int b = a + 1; b < _stationCount; b++)
                {
                    Vector2 delta = _slots[b].Center - _slots[a].Center;
                    float d2 = delta.LengthSquared();
                    if (d2 < minDistSq)
                    {
                        float dist = d2 > 1e-4f ? MathF.Sqrt(d2) : 0.0f;
                        Vector2 dir = dist > 1e-4f
                            ? delta / dist
                            : new Vector2(0.35f, 0.9367f);
                        float push = (minDist - dist) * 0.52f;
                        _slots[a].Center = ClampToPlot(_slots[a].Center - dir * push, plotX, plotY, plotW, plotH);
                        _slots[b].Center = ClampToPlot(_slots[b].Center + dir * push, plotX, plotY, plotW, plotH);
                        moved = true;
                    }
                }
            }

            if (!moved)
            {
                break;
            }
        }

        RefreshLocalizedText();
        QueueRedraw();
    }

    /// <summary>Toggles pinned state (<c>Ctrl+C</c>) and returns the new pinned flag.</summary>
    public bool TogglePinned()
    {
        _isPinned = !_isPinned;
        _autoFlashRemaining = 0.0;
        QueueRedraw();
        return _isPinned;
    }

    /// <summary>Explicitly sets whether the schematic is pinned open.</summary>
    public void SetPinned(bool pinned)
    {
        if (_isPinned == pinned)
        {
            return;
        }

        _isPinned = pinned;
        if (pinned)
        {
            _autoFlashRemaining = 0.0;
        }

        QueueRedraw();
    }

    /// <summary>Triggers the <c>3.5 s</c> auto-flash on station switch without altering pinned state.</summary>
    public void TriggerAutoFlash(double durationSeconds = AutoFlashDurationSeconds)
    {
        if (_stationCount <= 1)
        {
            return;
        }

        if (!_isPinned)
        {
            _autoFlashRemaining = Math.Max(_autoFlashRemaining, durationSeconds);
        }

        QueueRedraw();
    }

    /// <summary>Immediately hides the schematic and clears any active auto-flash/hover state.</summary>
    public void HideImmediate()
    {
        _autoFlashRemaining = 0.0;
        _alwaysVisibleInStation = false;
        _hoveredStationIndex = -1;
        _hoveredModeButton = false;
        _pointerInside = false;
        MouseDefaultCursorShape = CursorShape.Arrow;
        Visible = false;
        MouseFilter = MouseFilterEnum.Ignore;
    }

    /// <summary>
    /// Zero-allocation per-frame state sync. Updates node states, AI firing pulses, compact ammo
    /// bars, live-vs-safe mode presentation, bottom-right placement, and repaints only on change.
    /// </summary>
    public void SyncFrom(
        CrewManifest? manifest,
        GunnerSystem? gunners,
        int activeStationIndex,
        ulong crewAliveMask,
        bool hudVisible,
        bool paused,
        double deltaSeconds,
        float hudScale,
        Vector2 viewportSize,
        ColorVisionMode colorVision = ColorVisionMode.Default,
        bool highContrast = false,
        bool forceVisible = false,
        CrewControlMode controlMode = CrewControlMode.StationSelect,
        bool inGunnerStation = false,
        string? modeKeyLabel = null,
        bool mouseCaptured = false)
    {
        if (!ReferenceEquals(_manifest, manifest))
        {
            Configure(manifest);
        }

        _alwaysVisibleInStation = forceVisible;

        if (_stationCount <= 1 || !hudVisible || paused)
        {
            if (Visible)
            {
                Visible = false;
                MouseFilter = MouseFilterEnum.Ignore;
                _hoveredStationIndex = -1;
                _hoveredModeButton = false;
                _pointerInside = false;
                MouseDefaultCursorShape = CursorShape.Arrow;
            }
            return;
        }

        float dt = (float)Math.Clamp(deltaSeconds, 0.0, 0.1);
        if (!_isPinned && !forceVisible && _autoFlashRemaining > 0.0)
        {
            _autoFlashRemaining = Math.Max(0.0, _autoFlashRemaining - dt);
        }

        bool showing = forceVisible || _isPinned || _autoFlashRemaining > 0.0;
        if (!showing)
        {
            if (Visible)
            {
                Visible = false;
                MouseFilter = MouseFilterEnum.Ignore;
                _hoveredStationIndex = -1;
                _hoveredModeButton = false;
                _pointerInside = false;
                MouseDefaultCursorShape = CursorShape.Arrow;
            }
            return;
        }

        bool dirty = !Visible;
        if (!Visible)
        {
            Visible = true;
        }

        MouseFilterEnum desiredFilter = mouseCaptured ? MouseFilterEnum.Ignore : MouseFilterEnum.Stop;
        if (MouseFilter != desiredFilter)
        {
            MouseFilter = desiredFilter;
            if (mouseCaptured && (_pointerInside || _hoveredStationIndex >= 0 || _hoveredModeButton))
            {
                _pointerInside = false;
                _hoveredStationIndex = -1;
                _hoveredModeButton = false;
                MouseDefaultCursorShape = CursorShape.Arrow;
                dirty = true;
            }
        }

        if (_controlMode != controlMode || _inGunnerStation != inGunnerStation)
        {
            _controlMode = controlMode;
            _inGunnerStation = inGunnerStation;
            dirty = true;
        }

        string normalizedKey = string.IsNullOrEmpty(modeKeyLabel) ? "~" : modeKeyLabel;
        if (!string.Equals(_modeKeyLabel, normalizedKey, StringComparison.Ordinal))
        {
            _modeKeyLabel = normalizedKey;
            dirty = true;
        }

        if (ApplyAccessibility(colorVision, highContrast))
        {
            dirty = true;
        }

        float clampedScale = Mathf.Clamp(hudScale, 0.8f, 1.35f);
        if (MathF.Abs(clampedScale - _lastHudScale) > 1e-3f || viewportSize != _lastViewport)
        {
            _lastHudScale = clampedScale;
            _lastViewport = viewportSize;
            Scale = new Vector2(clampedScale, clampedScale);
            float scaledW = BaseWidth * clampedScale;
            float scaledH = BaseHeight * clampedScale;
            Position = new Vector2(
                Mathf.Max(12.0f, viewportSize.X - scaledW - MarginRightPx),
                Mathf.Max(80.0f, viewportSize.Y - scaledH - MarginBottomPx));
        }

        float targetAlpha = ResolveTargetAlpha(forceVisible);
        if (MathF.Abs(targetAlpha - _lastAlpha) > 0.01f)
        {
            _lastAlpha = targetAlpha;
            Modulate = new Color(1.0f, 1.0f, 1.0f, targetAlpha);
        }

        if (_activeStationIndex != activeStationIndex)
        {
            _activeStationIndex = activeStationIndex;
            dirty = true;
        }

        for (int i = 0; i < _stationCount; i++)
        {
            ref StationSlot slot = ref _slots[i];
            bool alive = manifest!.IsStationAvailable(i, crewAliveMask);
            bool isActive = i == activeStationIndex;

            bool reloading = false;
            bool cutout = false;
            bool overheated = false;
            bool wounded = false;
            float reloadProg = 0.0f;
            float ammoFrac = 1.0f;

            int mountIdx = slot.LinkedMountIndex;
            if (gunners is not null && mountIdx >= 0 && mountIdx < gunners.MountCount)
            {
                GunnerState crewState = gunners.MountCrewState(mountIdx);
                if (crewState == GunnerState.Killed)
                {
                    alive = false;
                }
                else if (crewState == GunnerState.Wounded)
                {
                    wounded = true;
                }

                GunnerMountTelemetry telem = gunners.GetMountTelemetry(mountIdx);
                reloading = telem.IsReloading;
                cutout = telem.IsCutout || gunners.MountIsOccluded(mountIdx);
                overheated = telem.IsOverheated;
                reloadProg = (float)Math.Clamp(telem.ReloadProgress, 0.0, 1.0);

                int initAmmo = gunners.MountInitialAmmo(mountIdx);
                ammoFrac = initAmmo > 0
                    ? Mathf.Clamp((float)telem.TotalAmmoRemaining / initAmmo, 0.0f, 1.0f)
                    : 0.0f;

                int firedNow = gunners.MountFiredCount(mountIdx);
                if (!slot.HasFiredInit)
                {
                    slot.HasFiredInit = true;
                    slot.LastFiredCount = firedNow;
                }
                else if (firedNow > slot.LastFiredCount)
                {
                    slot.LastFiredCount = firedNow;
                    // Subtle own-crew firing pulse when an unmanned AI mount fires.
                    if (!isActive && alive)
                    {
                        slot.FirePulseRemaining = FirePulseDurationSec;
                        dirty = true;
                    }
                }
            }

            if (slot.FirePulseRemaining > 0.0f)
            {
                slot.FirePulseRemaining = MathF.Max(0.0f, slot.FirePulseRemaining - dt);
                dirty = true;
            }

            NodeStatus nextStatus = !alive
                ? NodeStatus.Incapacitated
                : (isActive
                    ? NodeStatus.Active
                    : (reloading || cutout || overheated || wounded
                        ? NodeStatus.Amber
                        : NodeStatus.AiReady));

            if (slot.Status != nextStatus
                || slot.IsReloading != reloading
                || slot.IsCutout != cutout
                || slot.IsOverheated != overheated
                || MathF.Abs(slot.AmmoFraction - ammoFrac) > 0.02f
                || MathF.Abs(slot.ReloadProgress - reloadProg) > 0.03f)
            {
                slot.Status = nextStatus;
                slot.IsReloading = reloading;
                slot.IsCutout = cutout;
                slot.IsOverheated = overheated;
                slot.AmmoFraction = ammoFrac;
                slot.ReloadProgress = reloadProg;
                dirty = true;
            }
        }

        if (dirty)
        {
            QueueRedraw();
        }
    }

    private float ResolveTargetAlpha(bool forceVisible)
    {
        if (_inGunnerStation)
        {
            return _controlMode == CrewControlMode.StationSelect ? 1.0f : LiveIdleAlpha;
        }

        if (_pointerInside || _isPinned)
        {
            return 1.0f;
        }

        if (forceVisible)
        {
            return NonGunnerIdleAlpha;
        }

        return _autoFlashRemaining >= FadeOutWindowSec
            ? 1.0f
            : Mathf.Clamp((float)(_autoFlashRemaining / FadeOutWindowSec), 0.0f, 1.0f);
    }

    public override void _GuiInput(InputEvent @event)
    {
        if (!Visible || _stationCount <= 1 || MouseFilter == MouseFilterEnum.Ignore)
        {
            return;
        }

        if (@event is InputEventMouseMotion motion)
        {
            bool changed = !_pointerInside;
            _pointerInside = true;

            int hit = HitTestStation(motion.Position);
            bool modeHit = hit < 0 && CanClickModeBar() && _modeButtonRect.HasPoint(motion.Position);
            if (hit != _hoveredStationIndex || modeHit != _hoveredModeButton)
            {
                _hoveredStationIndex = hit;
                _hoveredModeButton = modeHit;
                changed = true;
            }

            MouseDefaultCursorShape = (hit >= 0 || modeHit) ? CursorShape.PointingHand : CursorShape.Arrow;
            AcceptEvent();
            if (changed)
            {
                QueueRedraw();
            }
            return;
        }

        if (@event is InputEventMouseButton button)
        {
            // Absorb EVERY mouse click inside the schematic panel so clicking near a dot,
            // on the silhouette, or on the header/footer NEVER leaks through to fire weapons.
            AcceptEvent();

            if (button.ButtonIndex == MouseButton.Left && button.Pressed)
            {
                PointerInteractionStarted?.Invoke();

                int hit = HitTestStation(button.Position);
                if (hit >= 0)
                {
                    StationClicked?.Invoke(hit);
                    return;
                }

                if (CanClickModeBar() && _modeButtonRect.HasPoint(button.Position))
                {
                    ModeButtonClicked?.Invoke();
                }
            }
        }
    }

    private bool CanClickModeBar() => _inGunnerStation || _isPinned;

    public override void _Draw()
    {
        if (_stationCount <= 1)
        {
            return;
        }

        if (!_silhouetteBuilt)
        {
            BuildVectorSilhouette();
        }

        bool isSafeSelectInteractive = (_inGunnerStation && _controlMode == CrewControlMode.StationSelect)
            || (!_inGunnerStation && (_pointerInside || _isPinned));
        bool isLiveWeapon = _inGunnerStation && _controlMode == CrewControlMode.WeaponControl;

        // Backdrop panel + mode-coded tactical border (cyan highlight in safe-select / hover).
        var panelRect = new Rect2(Vector2.Zero, new Vector2(BaseWidth, BaseHeight));
        DrawRect(panelRect, _bgColor, filled: true);
        Color frameBorder = isSafeSelectInteractive
            ? _safeAccent
            : (isLiveWeapon ? _activeGold.Lerp(_borderColor, 0.45f) : _borderColor);
        DrawRect(panelRect, frameBorder, filled: false, width: isSafeSelectInteractive ? 2.0f : 1.25f);
        if (isSafeSelectInteractive)
        {
            DrawLine(new Vector2(2.0f, 1.5f), new Vector2(BaseWidth - 2.0f, 1.5f), _safeAccent, 2.0f);
        }

        // Header bar: localized title + direct-jump digit hint.
        DrawLine(new Vector2(6.0f, HeaderHeight), new Vector2(BaseWidth - 6.0f, HeaderHeight), _borderColor, 0.9f);
        DrawString(_font, new Vector2(10.0f, 16.5f), _txtTitle, HorizontalAlignment.Left, BaseWidth - 54.0f, 11, _textPrimary);
        DrawString(_font, new Vector2(10.0f, 16.5f), "1-0", HorizontalAlignment.Right, BaseWidth - 20.0f, 9, _textMuted);

        // Mode status / clickable toggle bar directly beneath header.
        DrawModeBar(isLiveWeapon, isSafeSelectInteractive);

        // Minimal vector top-down own-aircraft planform silhouette (zero enemy radar markers!).
        DrawColoredPolygon(_wingPoly, _silhouetteFill);
        DrawPolyline(_wingPoly, _silhouetteStroke, 1.1f, true);
        DrawLine(_wingPoly[_wingPoly.Length - 1], _wingPoly[0], _silhouetteStroke, 1.1f, true);
        DrawColoredPolygon(_tailPoly, _silhouetteFill);
        DrawPolyline(_tailPoly, _silhouetteStroke, 1.0f, true);
        DrawLine(_tailPoly[_tailPoly.Length - 1], _tailPoly[0], _silhouetteStroke, 1.0f, true);
        DrawColoredPolygon(_fuselagePoly, _silhouetteFill);
        DrawPolyline(_fuselagePoly, _silhouetteStroke, 1.2f, true);

        if (_engineCount == 1 || _engineCount == 3)
        {
            DrawRect(_noseNacelleRect, _silhouetteFill, filled: true);
            DrawRect(_noseNacelleRect, _silhouetteStroke, filled: false, width: 0.9f);
        }

        int wingNacelles = _engineCount >= 4 ? 4 : (_engineCount >= 2 ? 2 : 0);
        for (int n = 0; n < wingNacelles; n++)
        {
            DrawRect(_nacelleRects[n], _silhouetteFill, filled: true);
            DrawRect(_nacelleRects[n], _silhouetteStroke, filled: false, width: 0.9f);
        }

        // Clickable numbered station nodes.
        for (int i = 0; i < _stationCount; i++)
        {
            ref readonly StationSlot slot = ref _slots[i];
            Vector2 c = slot.Center;
            Color fill = slot.Status switch
            {
                NodeStatus.Active => _activeGold,
                NodeStatus.AiReady => _aiGreen,
                NodeStatus.Amber => _warnAmber,
                _ => _kiaRed,
            };

            // Subtle expanding amber-gold ring when an AI-manned gun mount fires.
            if (slot.FirePulseRemaining > 0.0f)
            {
                float pulseNorm = 1.0f - slot.FirePulseRemaining / FirePulseDurationSec;
                float pulseR = NodeRadius + 3.0f + pulseNorm * 10.0f;
                Color pulseCol = new(_activeGold.R, _activeGold.G, _activeGold.B, (1.0f - pulseNorm) * 0.80f);
                DrawArc(c, pulseR, 0.0f, Mathf.Tau, 24, pulseCol, 1.8f, true);
            }

            if (i == _hoveredStationIndex)
            {
                DrawArc(c, NodeRadius + 3.8f, 0.0f, Mathf.Tau, 24, _safeAccent, 1.9f, true);
            }
            else if (slot.Status == NodeStatus.Active)
            {
                DrawArc(c, NodeRadius + 2.8f, 0.0f, Mathf.Tau, 24, _activeGold, 1.5f, true);
            }

            DrawCircle(c, NodeRadius, fill);
            DrawArc(c, NodeRadius, 0.0f, Mathf.Tau, 20, _bgColor, 1.2f, true);

            // Reload progress sweep around the node perimeter while swapping drums.
            if (slot.IsReloading && slot.Status != NodeStatus.Incapacitated)
            {
                float endAngle = -Mathf.Pi * 0.5f + Mathf.Tau * slot.ReloadProgress;
                DrawArc(c, NodeRadius + 1.8f, -Mathf.Pi * 0.5f, endAngle, 20, _textPrimary, 1.6f, true);
            }

            if (slot.Status == NodeStatus.Incapacitated)
            {
                DrawLine(c + new Vector2(-6.5f, -6.5f), c + new Vector2(6.5f, 6.5f), _textPrimary, 1.6f, true);
            }

            string digit = i < StationKeyLabels.Length ? StationKeyLabels[i] : string.Empty;
            DrawString(
                _font,
                new Vector2(c.X - 10.0f, c.Y + 4.0f),
                digit,
                HorizontalAlignment.Center,
                20.0f,
                11,
                slot.Status == NodeStatus.Incapacitated ? _textPrimary : _nodeDarkText);

            // Compact ammo fill bar directly below each gunner station node.
            if (slot.Kind == CrewStationKind.Gunner)
            {
                const float barW = 18.0f;
                const float barH = 2.6f;
                var barRect = new Rect2(c.X - barW * 0.5f, c.Y + NodeRadius + 2.5f, barW, barH);
                DrawRect(barRect, _bgColor, filled: true);
                if (slot.AmmoFraction > 0.01f)
                {
                    Color ammoCol = slot.AmmoFraction < 0.20f ? _warnAmber : fill;
                    DrawRect(new Rect2(barRect.Position, new Vector2(barW * slot.AmmoFraction, barH)), ammoCol, filled: true);
                }
            }
        }

        // Footer bar: hovered (or active) localized station name + status or click badge.
        float footerTop = BaseHeight - FooterHeight;
        DrawLine(new Vector2(6.0f, footerTop), new Vector2(BaseWidth - 6.0f, footerTop), _borderColor, 0.9f);
        int focusIdx = _hoveredStationIndex >= 0 && _hoveredStationIndex < _stationCount
            ? _hoveredStationIndex
            : (_activeStationIndex >= 0 && _activeStationIndex < _stationCount ? _activeStationIndex : 0);
        string focusName = _stationNames[focusIdx] ?? string.Empty;
        string statusSuffix = ResolveFooterStatus(in _slots[focusIdx]);
        bool showClickHint = string.IsNullOrEmpty(statusSuffix)
            && _hoveredStationIndex >= 0
            && _hoveredStationIndex != _activeStationIndex;
        string rightText = showClickHint ? _txtClickHint : statusSuffix;
        DrawString(_font, new Vector2(10.0f, BaseHeight - 7.5f), focusName, HorizontalAlignment.Left, BaseWidth - 94.0f, 10, _textPrimary);
        if (!string.IsNullOrEmpty(rightText))
        {
            Color stCol = showClickHint
                ? _safeAccent
                : (_slots[focusIdx].Status == NodeStatus.Incapacitated ? _kiaRed : _warnAmber);
            DrawString(_font, new Vector2(10.0f, BaseHeight - 7.5f), rightText, HorizontalAlignment.Right, BaseWidth - 20.0f, 9, stCol);
        }
    }

    private void DrawModeBar(bool isLiveWeapon, bool isSafeSelectInteractive)
    {
        Rect2 r = _modeButtonRect;
        Color fill;
        Color border;
        Color fg;
        string label;
        bool solidDot;

        if (isLiveWeapon)
        {
            fill = _liveFill;
            border = _activeGold;
            fg = _activeGold;
            label = _txtWeaponLive;
            solidDot = true;
        }
        else if (_inGunnerStation)
        {
            fill = _hoveredModeButton ? _safeHoverFill : _safeFill;
            border = _hoveredModeButton ? _textPrimary : _safeAccent;
            fg = _hoveredModeButton ? _textPrimary : _safeAccent;
            label = _txtOperateWeapon;
            solidDot = false;
        }
        else
        {
            fill = _hoveredModeButton ? _safeHoverFill : _safeFill;
            border = isSafeSelectInteractive ? _safeAccent : _borderColor;
            fg = isSafeSelectInteractive ? _safeAccent : _textMuted;
            label = _txtSelectSafe;
            solidDot = false;
        }

        DrawRect(r, fill, filled: true);
        DrawRect(r, border, filled: false, width: _hoveredModeButton ? 1.5f : 1.0f);

        Vector2 dotCenter = new(r.Position.X + 11.0f, r.Position.Y + r.Size.Y * 0.5f);
        if (solidDot)
        {
            DrawCircle(dotCenter, 3.6f, fg);
        }
        else
        {
            DrawArc(dotCenter, 3.6f, 0.0f, Mathf.Tau, 16, fg, 1.5f, true);
        }

        DrawString(
            _font,
            new Vector2(r.Position.X + 20.0f, r.Position.Y + 14.5f),
            label,
            HorizontalAlignment.Left,
            r.Size.X - 44.0f,
            10,
            fg);

        if (_inGunnerStation || _isPinned)
        {
            float keyTextW = _font.GetStringSize(_modeKeyLabel, HorizontalAlignment.Left, -1.0f, 10).X;
            float capW = Mathf.Clamp(Mathf.Ceil(keyTextW + 10.0f), 20.0f, 64.0f);
            float capH = 15.0f;
            var capRect = new Rect2(r.End.X - capW - 4.0f, r.Position.Y + (r.Size.Y - capH) * 0.5f, capW, capH);
            DrawRect(capRect, _bgColor, filled: true);
            DrawRect(capRect, fg, filled: false, width: 1.0f);
            DrawString(
                _font,
                new Vector2(capRect.Position.X, capRect.Position.Y + 11.5f),
                _modeKeyLabel,
                HorizontalAlignment.Center,
                capW,
                10,
                _textPrimary);
        }
    }

    private int HitTestStation(Vector2 localPos)
    {
        int best = -1;
        float bestDistSq = HitRadiusSq;
        for (int i = 0; i < _stationCount; i++)
        {
            float d2 = localPos.DistanceSquaredTo(_slots[i].Center);
            if (d2 <= bestDistSq)
            {
                bestDistSq = d2;
                best = i;
            }
        }

        return best;
    }

    private string ResolveFooterStatus(in StationSlot slot)
    {
        if (slot.Status == NodeStatus.Incapacitated) return _txtKia;
        if (slot.IsOverheated) return _txtOverheat;
        if (slot.IsReloading) return _txtReloading;
        if (slot.IsCutout) return _txtCutout;
        return string.Empty;
    }

    private void OnLanguageChanged()
    {
        RefreshLocalizedText();
        QueueRedraw();
    }

    private void RefreshLocalizedText()
    {
        _txtTitle = TrOrDefault("crew.hud.schematic_title", "CREW STATIONS");
        _txtReloading = TrOrDefault("crew.hud.reloading", "RELOADING");
        _txtCutout = TrOrDefault("crew.hud.cutout", "AIRFRAME CUTOUT");
        _txtOverheat = TrOrDefault("crew.hud.overheat", "BARREL OVERHEAT");
        _txtKia = TrOrDefault("crew.hud.kia", "CREW INCAPACITATED");
        _txtWeaponLive = TrOrDefault("crew.hud.schematic_weapon_live", "WEAPON LIVE");
        _txtOperateWeapon = TrOrDefault("crew.hud.schematic_operate_weapon", "SAFE · OPERATE");
        _txtSelectSafe = TrOrDefault("crew.hud.schematic_select_safe", "SELECT POSITION");
        _txtClickHint = TrOrDefault("crew.hud.schematic_click_hint", "CLICK");

        if (_manifest is null)
        {
            return;
        }

        for (int i = 0; i < _stationCount; i++)
        {
            CrewStationDefinition def = _manifest[i];
            string key = def.DisplayNameKey;
            _stationNames[i] = LocalizationService.Catalog.ContainsKey(key)
                ? LocalizationService.Tr(key)
                : def.Id.Replace('_', ' ').ToUpperInvariant();
        }
    }

    private static string TrOrDefault(string key, string fallback) =>
        LocalizationService.Catalog.ContainsKey(key) ? LocalizationService.Tr(key) : fallback;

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
        _bgColor = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
        _borderColor = UiAccessibility.ToColor(p.PanelBorder, borderAlpha);
        _textPrimary = highContrast ? new Color(0.99f, 1.00f, 0.99f) : UiAccessibility.ToColor(p.TextPrimary);
        _textMuted = UiAccessibility.ToColor(p.TextMuted);
        _activeGold = UiAccessibility.ToColor(p.FocusHighlight);
        _aiGreen = UiAccessibility.ToColor(p.Friendly);
        _warnAmber = UiAccessibility.ToColor(p.Caution);
        _kiaRed = UiAccessibility.ToColor(p.Danger);
        _safeAccent = UiAccessibility.ToColor(p.Accent);
        _safeFill = new Color(_safeAccent.R * 0.20f, _safeAccent.G * 0.24f, _safeAccent.B * 0.28f, highContrast ? 0.96f : 0.90f);
        _safeHoverFill = new Color(_safeAccent.R * 0.32f, _safeAccent.G * 0.36f, _safeAccent.B * 0.42f, 0.96f);
        _liveFill = new Color(_activeGold.R * 0.22f, _activeGold.G * 0.19f, _activeGold.B * 0.12f, highContrast ? 0.96f : 0.90f);
        return true;
    }

    private void BuildVectorSilhouette()
    {
        _silhouetteBuilt = true;
        float cx = BaseWidth * 0.5f;
        float topY = PlotTopY + 4.0f;
        float botY = BaseHeight - FooterHeight - PlanformPadBottom - 4.0f;
        float len = botY - topY;
        float halfSpan = BaseWidth * 0.44f;

        // Clean symmetric fuselage outline.
        _fuselagePoly[0] = new Vector2(cx, topY);
        _fuselagePoly[1] = new Vector2(cx + 12.0f, topY + len * 0.11f);
        _fuselagePoly[2] = new Vector2(cx + 13.0f, topY + len * 0.52f);
        _fuselagePoly[3] = new Vector2(cx + 8.0f, topY + len * 0.88f);
        _fuselagePoly[4] = new Vector2(cx + 4.5f, botY);
        _fuselagePoly[5] = new Vector2(cx - 4.5f, botY);
        _fuselagePoly[6] = new Vector2(cx - 8.0f, topY + len * 0.88f);
        _fuselagePoly[7] = new Vector2(cx - 13.0f, topY + len * 0.52f);
        _fuselagePoly[8] = new Vector2(cx - 12.0f, topY + len * 0.11f);
        _fuselagePoly[9] = _fuselagePoly[0];

        // Tapered WW2 bomber/multi-crew main wing planform.
        float wingLeadY = topY + len * 0.27f;
        float wingTrailY = topY + len * 0.48f;
        float tipLeadY = topY + len * 0.34f;
        float tipTrailY = topY + len * 0.45f;
        _wingPoly[0] = new Vector2(cx - 11.0f, wingLeadY);
        _wingPoly[1] = new Vector2(cx + 11.0f, wingLeadY);
        _wingPoly[2] = new Vector2(cx + halfSpan, tipLeadY);
        _wingPoly[3] = new Vector2(cx + halfSpan, tipTrailY);
        _wingPoly[4] = new Vector2(cx + 11.0f, wingTrailY);
        _wingPoly[5] = new Vector2(cx - 11.0f, wingTrailY);
        _wingPoly[6] = new Vector2(cx - halfSpan, tipTrailY);
        _wingPoly[7] = new Vector2(cx - halfSpan, tipLeadY);

        // Horizontal tailplane.
        float tailLeadY = topY + len * 0.84f;
        float tailTrailY = topY + len * 0.94f;
        float tailSpan = BaseWidth * 0.18f;
        _tailPoly[0] = new Vector2(cx - 6.0f, tailLeadY);
        _tailPoly[1] = new Vector2(cx + 6.0f, tailLeadY);
        _tailPoly[2] = new Vector2(cx + tailSpan, tailLeadY + 5.0f);
        _tailPoly[3] = new Vector2(cx + tailSpan, tailTrailY);
        _tailPoly[4] = new Vector2(cx - tailSpan, tailTrailY);
        _tailPoly[5] = new Vector2(cx - tailSpan, tailLeadY + 5.0f);

        // Single/tri-engine nose cowling + twin/quad wing engine nacelles.
        _noseNacelleRect = new Rect2(cx - 3.5f, topY + 2.0f, 7.0f, 10.0f);
        float nacY = wingLeadY - 7.0f;
        _nacelleRects[0] = new Rect2(cx - 33.0f, nacY, 8.0f, 18.0f);
        _nacelleRects[1] = new Rect2(cx + 25.0f, nacY, 8.0f, 18.0f);
        _nacelleRects[2] = new Rect2(cx - 60.0f, nacY + 4.0f, 7.5f, 16.0f);
        _nacelleRects[3] = new Rect2(cx + 52.5f, nacY + 4.0f, 7.5f, 16.0f);
    }

    private static int InferEngineCount(string aircraftId) => aircraftId switch
    {
        "b17g" or "b24j" or "lancaster-b1" or "halifax-b3" => 4,
        "ju52-3m" or "sm79" => 3,
        "ju87d" or "po2" or "d3a1" => 1,
        _ => 2,
    };

    private static Vector2 ClampToPlot(Vector2 p, float x, float y, float w, float h) =>
        new(
            Mathf.Clamp(p.X, x + NodeRadius + 3.0f, x + w - NodeRadius - 3.0f),
            Mathf.Clamp(p.Y, y + NodeRadius + 3.0f, y + h - NodeRadius - 7.0f));
}
