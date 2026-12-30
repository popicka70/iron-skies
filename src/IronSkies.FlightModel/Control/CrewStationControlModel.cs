namespace IronSkies.FlightModel.Control;

/// <summary>
/// Explicit operating mode for multi-crew stations (ADR-0064 / Spec 0131).
/// Strictly separates live weapon operation from free-cursor station selection so
/// clicking a crew position can never fire weapons.
/// </summary>
public enum CrewControlMode : byte
{
    /// <summary>
    /// Actively operating the station's weapon (mouse captured in Gunner stations for
    /// unbounded 360-degree traverse; weapon trigger enabled once any UI click latch clears).
    /// </summary>
    WeaponControl = 0,

    /// <summary>
    /// Selecting crew positions with a visible OS cursor (turret mouse aiming, ADS, and
    /// all gunner weapon triggers strictly inhibited).
    /// </summary>
    StationSelect = 1,
}

/// <summary>
/// High-level station role used by <see cref="CrewStationControlModel"/> independently
/// of Godot camera enums, allowing 1:1 Single-Player and Multiplayer parity.
/// </summary>
public enum CrewStationRole : byte
{
    Pilot = 0,
    Gunner = 1,
    Bombardier = 2,
    Observer = 3,
}

/// <summary>
/// Outcome of an unhandled left mouse button press in a gunner 3D view.
/// </summary>
public enum GunnerWorldClickResult : byte
{
    /// <summary>Click occurred over the crew schematic — ignore and latch LMB release.</summary>
    IgnoredOverSchematic = 0,

    /// <summary>
    /// Click transitioned from <see cref="CrewControlMode.StationSelect"/> (or uncaptured
    /// focus loss) into <see cref="CrewControlMode.WeaponControl"/> without firing a round.
    /// </summary>
    EnteredWeaponControlWithoutFiring = 1,

    /// <summary>Click suppressed because a prior UI/transition LMB release latch is active.</summary>
    SuppressedByLatch = 2,

    /// <summary>Deliberate fresh trigger pull in live <see cref="CrewControlMode.WeaponControl"/>.</summary>
    FireWeapon = 3,
}

/// <summary>
/// Zero-allocation, engine-free state machine governing multi-crew weapon operation vs.
/// station selection, LMB release latching, mouse-capture arbitration, and non-pilot
/// crew-schematic visibility (ADR-0064 / Spec 0131). Shared 1:1 by Single-Player and
/// Multiplayer.
/// </summary>
public sealed class CrewStationControlModel
{
    private CrewControlMode _mode = CrewControlMode.WeaponControl;
    private bool _schematicPinned;
    private bool _suppressMouseFireUntilLmbReleased;

    /// <summary>Current gunner control mode (<see cref="CrewControlMode.WeaponControl"/> or <see cref="CrewControlMode.StationSelect"/>).</summary>
    public CrewControlMode Mode => _mode;

    /// <summary>True when the crew schematic is explicitly pinned open (Pilot cockpit or full-screen bombsight eyepiece).</summary>
    public bool IsSchematicPinned => _schematicPinned;

    /// <summary>
    /// True while mouse weapon fire is latched off until the physical left mouse button is
    /// released (prevents 240 Hz physics polling from firing after a UI/mode click).
    /// </summary>
    public bool IsMouseFireLatched => _suppressMouseFireUntilLmbReleased;

    /// <summary>Resets all state to default flight startup (Pilot weapon control, unpinned, unlatched).</summary>
    public void Reset()
    {
        _mode = CrewControlMode.WeaponControl;
        _schematicPinned = false;
        _suppressMouseFireUntilLmbReleased = false;
    }

    /// <summary>
    /// Updates the LMB release latch from the live physical button state. Call at the start
    /// of every physics control read so a latched click clears strictly on button release.
    /// </summary>
    public void UpdatePointerButtonState(bool lmbCurrentlyDown)
    {
        if (!lmbCurrentlyDown)
        {
            _suppressMouseFireUntilLmbReleased = false;
        }
    }

    /// <summary>
    /// Records a left mouse button press anywhere inside an interactive HUD/UI overlay
    /// (crew schematic, navigation map, etc.), latching mouse weapon fire off until the
    /// button is released.
    /// </summary>
    public void OnUiOverlayPointerPressed()
    {
        _suppressMouseFireUntilLmbReleased = true;
    }

    /// <summary>
    /// Records a left mouse button press anywhere inside the crew schematic panel
    /// (station dot, mode button, or panel backdrop), latching mouse weapon fire off
    /// until the button is released.
    /// </summary>
    public void OnSchematicPointerPressed() => OnUiOverlayPointerPressed();

    /// <summary>
    /// Latches mouse weapon fire when closing an interactive overlay (e.g. Large Navigation Map)
    /// if LMB is still physically held from clicking a close button.
    /// </summary>
    public void OnUiOverlayClosed(bool lmbCurrentlyDown)
    {
        if (lmbCurrentlyDown)
        {
            _suppressMouseFireUntilLmbReleased = true;
        }
    }

    /// <summary>
    /// Latches mouse weapon fire when returning from pause/debrief/in-game menus if LMB
    /// is still held from clicking a menu button.
    /// </summary>
    public void OnMenuClosed(bool lmbCurrentlyDown) => OnUiOverlayClosed(lmbCurrentlyDown);

    /// <summary>
    /// Updates control mode on station entry. Clicking a gunner node on the schematic keeps
    /// <see cref="CrewControlMode.StationSelect"/> active (cursor stays over the silhouette,
    /// weapons remain safe for multi-seat browsing), while keyboard switching (<c>F7</c>,
    /// <c>1–0</c>) enters <see cref="CrewControlMode.WeaponControl"/> directly.
    /// </summary>
    public void OnStationEntered(CrewStationRole role, bool fromSchematicClick)
    {
        if (fromSchematicClick)
        {
            _suppressMouseFireUntilLmbReleased = true;
        }

        switch (role)
        {
            case CrewStationRole.Pilot:
                _mode = CrewControlMode.WeaponControl;
                if (fromSchematicClick)
                {
                    _schematicPinned = false;
                }
                break;

            case CrewStationRole.Gunner:
                if (fromSchematicClick)
                {
                    _mode = CrewControlMode.StationSelect;
                }
                else
                {
                    _mode = CrewControlMode.WeaponControl;
                    _schematicPinned = false;
                }
                break;

            case CrewStationRole.Bombardier:
            case CrewStationRole.Observer:
                _mode = CrewControlMode.StationSelect;
                if (fromSchematicClick)
                {
                    _schematicPinned = false;
                }
                break;
        }
    }

    /// <summary>
    /// Explicitly enters <see cref="CrewControlMode.WeaponControl"/> (e.g. clicking the
    /// schematic mode button, clicking the 3D turret view, or pressing the mode key).
    /// </summary>
    public void EnterWeaponControl(bool latchLmbRelease)
    {
        _mode = CrewControlMode.WeaponControl;
        _schematicPinned = false;
        if (latchLmbRelease)
        {
            _suppressMouseFireUntilLmbReleased = true;
        }
    }

    /// <summary>
    /// Explicitly enters <see cref="CrewControlMode.StationSelect"/> (weapons safe, visible cursor).
    /// </summary>
    public void EnterStationSelect(CrewStationRole role, bool pinSchematic = false)
    {
        _mode = CrewControlMode.StationSelect;
        if (role == CrewStationRole.Pilot || pinSchematic)
        {
            _schematicPinned = true;
        }
    }

    /// <summary>
    /// Toggles control mode (<c>~</c> / <c>Ctrl+C</c> / schematic mode button):
    /// in a Gunner station flips <see cref="CrewControlMode.WeaponControl"/> &lt;-&gt;
    /// <see cref="CrewControlMode.StationSelect"/>; in Pilot or full-screen bombsight eyepiece
    /// toggles the pinned crew schematic; returns true if state changed.
    /// </summary>
    public bool ToggleControlMode(
        CrewStationRole role,
        bool hasNonPilotStations,
        bool fullScreenBombsightActive,
        bool latchLmbRelease = false)
    {
        if (!hasNonPilotStations)
        {
            return false;
        }

        if (latchLmbRelease)
        {
            _suppressMouseFireUntilLmbReleased = true;
        }

        if (role == CrewStationRole.Gunner)
        {
            if (_mode == CrewControlMode.WeaponControl)
            {
                _mode = CrewControlMode.StationSelect;
            }
            else
            {
                _mode = CrewControlMode.WeaponControl;
                _schematicPinned = false;
            }
            return true;
        }

        if (role == CrewStationRole.Pilot || fullScreenBombsightActive)
        {
            _schematicPinned = !_schematicPinned;
            return true;
        }

        return false;
    }

    /// <summary>
    /// Resolves an unhandled left mouse button press in a gunner 3D view. Clicking the 3D
    /// view while in <see cref="CrewControlMode.StationSelect"/> (or after OS focus loss
    /// uncaptured the mouse) transitions smoothly into <see cref="CrewControlMode.WeaponControl"/>
    /// with the LMB release latch armed so that grab click never fires a round.
    /// </summary>
    public GunnerWorldClickResult OnGunnerWorldLeftClick(
        bool pointerOverSchematic,
        bool mouseCaptured)
    {
        if (pointerOverSchematic)
        {
            _suppressMouseFireUntilLmbReleased = true;
            return GunnerWorldClickResult.IgnoredOverSchematic;
        }

        if (_mode != CrewControlMode.WeaponControl || !mouseCaptured)
        {
            EnterWeaponControl(latchLmbRelease: true);
            return GunnerWorldClickResult.EnteredWeaponControlWithoutFiring;
        }

        if (_suppressMouseFireUntilLmbReleased)
        {
            return GunnerWorldClickResult.SuppressedByLatch;
        }

        return GunnerWorldClickResult.FireWeapon;
    }

    /// <summary>Returns the effective UI control mode for the given station role.</summary>
    public CrewControlMode EffectiveControlMode(CrewStationRole role) => role switch
    {
        CrewStationRole.Gunner => _mode,
        CrewStationRole.Bombardier => CrewControlMode.StationSelect,
        CrewStationRole.Observer => CrewControlMode.StationSelect,
        _ => _schematicPinned ? CrewControlMode.StationSelect : CrewControlMode.WeaponControl,
    };

    /// <summary>True when actively operating a gunner station's weapon (guns live, aiming active).</summary>
    public bool IsOperatingGunnerWeapon(CrewStationRole role) =>
        role == CrewStationRole.Gunner && _mode == CrewControlMode.WeaponControl;

    /// <summary>True when mouse capture should be enabled for the current view and mode.</summary>
    public bool ShouldCaptureMouse(
        CrewStationRole role,
        bool uiModalOpen,
        bool fullScreenBombsightActive,
        bool bombsightRmbPanning,
        bool rmbHeld,
        bool mmbHeld)
    {
        if (uiModalOpen)
        {
            return false;
        }

        if (role == CrewStationRole.Gunner)
        {
            return _mode == CrewControlMode.WeaponControl;
        }

        if (fullScreenBombsightActive)
        {
            return bombsightRmbPanning;
        }

        if (role == CrewStationRole.Observer)
        {
            return (rmbHeld || mmbHeld) && !_schematicPinned;
        }

        return rmbHeld;
    }

    /// <summary>
    /// True when the bottom-right aircraft crew silhouette should be displayed.
    /// Always visible in non-pilot stations (except full-screen hooded bombsight eyepiece
    /// unless pinned/flashing); hidden by default in Pilot cockpit unless pinned or auto-flashing.
    /// </summary>
    public bool ShouldShowSchematic(
        CrewStationRole role,
        bool hasNonPilotStations,
        bool hudVisible,
        bool uiModalOpen,
        bool fullScreenBombsightActive,
        bool autoFlashActive)
    {
        if (!hasNonPilotStations || !hudVisible || uiModalOpen)
        {
            return false;
        }

        if (role == CrewStationRole.Pilot || fullScreenBombsightActive)
        {
            return _schematicPinned || autoFlashActive;
        }

        return true;
    }

    /// <summary>True when mouse motion should slew the active gunner turret or free-look.</summary>
    public bool CanAimGunnerWithMouse(CrewStationRole role, bool mouseCaptured) =>
        role == CrewStationRole.Gunner
        && _mode == CrewControlMode.WeaponControl
        && mouseCaptured;

    /// <summary>True when right-mouse ADS (Nestle to Sight) is permitted in the active station.</summary>
    public bool CanAdsGunner(CrewStationRole role, bool uiModalOpen = false) =>
        !uiModalOpen && role == CrewStationRole.Gunner && _mode == CrewControlMode.WeaponControl;

    /// <summary>
    /// True when left-mouse polling is permitted to fire the active gunner weapon.
    /// Blocked in <see cref="CrewControlMode.StationSelect"/>, whenever a modal UI/Large Map
    /// is open, whenever the mouse is uncaptured, whenever hovering over the schematic, and
    /// while the LMB release latch is active.
    /// </summary>
    public bool CanFireGunnerMouseWeapons(
        CrewStationRole role,
        bool pointerOverSchematic,
        bool mouseCaptured,
        bool uiModalOpen = false) =>
        !uiModalOpen
        && role == CrewStationRole.Gunner
        && _mode == CrewControlMode.WeaponControl
        && mouseCaptured
        && !pointerOverSchematic
        && !_suppressMouseFireUntilLmbReleased;

    /// <summary>
    /// True when keyboard (<c>Space</c>) or HOTAS <c>Fire</c> is permitted to fire the
    /// active gunner weapon. Strictly blocked in <see cref="CrewControlMode.StationSelect"/>
    /// or while a modal UI/Large Map is open so weapons stay genuinely safe.
    /// </summary>
    public bool CanFireGunnerKeyboardWeapons(CrewStationRole role, bool uiModalOpen = false) =>
        !uiModalOpen && role == CrewStationRole.Gunner && _mode == CrewControlMode.WeaponControl;

    /// <summary>
    /// Forward pilot weapons NEVER fire on left mouse click (ADR-0071 / Spec 0170):
    /// outside defensive gunner positions the mouse pointer and LMB are strictly dedicated
    /// to clickable in-flight UI (navigation map, crew schematic, bombsight dials), while
    /// forward weapons fire via keyboard (<c>Space</c>, <c>Ctrl+1/2</c>) or HOTAS.
    /// </summary>
    public bool CanFirePilotMouseWeapons(
        CrewStationRole role,
        bool bombsightInteractive,
        bool pointerOverSchematic) => false;

    /// <summary>True when keyboard/HOTAS forward pilot weapons are permitted.</summary>
    public bool CanFirePilotKeyboardWeapons(CrewStationRole role) =>
        role == CrewStationRole.Pilot;
}
