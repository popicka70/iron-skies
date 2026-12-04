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
