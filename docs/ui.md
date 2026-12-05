# UI screens and Back navigation

The main menu is the graph root. Every child screen has a visible **Back** button and
Escape performs the same action. The launcher browser, join form and host action are
parts of the root screen rather than separate dialogs.

| Screen / dialog | Opened from | Back target | Back control / Escape behavior |
| --- | --- | --- | --- |
| Main menu | Application start or returning from a game | None (graph root) | Escape does not quit; **Quit** is the explicit exit action. |
| Single-player setup | Main menu; single-player in-game menu | Main menu | **Back** or Escape. |
| Mission selection | Main menu | Main menu | **Back** or Escape. |
| Multiplayer browser / join / host | Inline on main menu | Main menu (already on it) | No child state to leave. A failed join/authentication returns here automatically. |
| Settings | Main menu or single-player setup | The opener: main menu or single-player setup | **Back** or Escape. |
| Key bindings | Settings | Settings | **Back** or Escape. While waiting for a key, Escape cancels only the capture; the next Escape returns. |
| Joystick / HOTAS | Settings | Settings | **Back** or Escape. While binding/calibrating, Escape cancels the active operation first. |
| Aircraft gallery | Main menu | Main menu | **Back to Menu** or Escape. |
| Single-player pause menu | Current flight via Escape or gamepad Start | Flight | **Continue**, Escape or gamepad Start resumes and recaptures the mouse. |
| Single-player pause confirmation | Restart, Main menu or Exit action | Pause menu | **No** or Escape cancels; **Yes** performs the action. |
| Multiplayer in-game menu | Current multiplayer flight via Escape or gamepad Start | Flight | **Continue**, Escape or gamepad Start. The flight/network continue and the last controls stay held. |
| Multiplayer confirmation | Leave server, Main menu or Exit action | Multiplayer in-game menu | **No** or Escape cancels; **Yes** disconnects/returns/exits. |
| Authentication failure message | Multiplayer join | Multiplayer browser on the main menu | Timed return to the previous safe browser screen. |

## Navigation rules

- **Back never quits.** Exit and Quit are separate, explicitly labelled actions.
- Confirmation dialogs always have a non-destructive No path.
- Scene transitions unpause the single-player tree before changing scenes.
- The launcher stores actual history, so Settings opened from single-player setup
  returns there instead of always returning to the main menu.
- Key bindings can persist modifier chords. All default trim chords use the same
  comma/period pair: elevator with no modifier, aileron with Shift, rudder with Ctrl;
  Z resets all three. The binding screen shows the complete chord and rejects only an
  exact duplicate chord.
- The HOTAS screen enumerates separate pitch/roll/yaw trim axes, directional trim
  buttons and Reset all trim; bindings remain per enum name and are saved to isolated
  `hotas_axis_*` / `hotas_button_*` sections.

## Visual review

The 1280×720 captures under `docs/media/ui/` use isolated user-data directories.
Review copies were downscaled before inspection; the committed PNGs retain the
1280×720 dimensions.

| Capture | Review |
| --- | --- |
| `main-menu.png` | Root actions, LAN browser, join fields, Settings and explicit Quit fit in a consistent dark panel over the launcher background. |
| `single-player.png` | Aircraft/start/weather summary, current start marker, scrollable starts, configuration action and Back are visible. |
| `missions.png` | All three mission choices and Back remain visible above the dimmed root screen. |
| `settings.png` | Controls and selectors fit within the panel; Joystick/HOTAS, Key bindings and Back are visible at 720 px height. |
| `key-bindings.png` | Scrollable bindings include `Shift+,/.` aileron trim, `Ctrl+,/.` rudder trim and `Z` all-trim reset; Reset defaults and Back remain visible. |
| `hotas.png` | Pitch/roll/yaw trim axes appear in the enum-driven continuous-axis list; device refresh, Reset HOTAS and Back remain visible. |
| `hotas-trim-buttons.png` | Scrolled HOTAS proof shows directional elevator/aileron/rudder trim buttons plus Reset all trim and a visible Back control. |
| `gallery.png` | Aircraft controls, view snapshots, zoom strip and Back to Menu remain legible over the gallery scene. |
| `pause-menu.png` | Centred pause panel clearly lists Continue, Restart, Change mission/aircraft, Main menu and Exit game over a dimmed frozen cockpit. |
| `pause-confirmation.png` | The restart confirmation has a clear Yes/No choice over the dimmed pause screen. |
| `multiplayer-menu.png` | Live terrain remains visible behind the non-pausing in-game menu; the subtitle states that the server and flight continue. |
| `multiplayer-confirmation.png` | Leave-server confirmation has a visible Yes/No return path over the live multiplayer view. |
