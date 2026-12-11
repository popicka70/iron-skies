# Spitfire LF Mk IX fuselage closures

Sheets are 1200 px wide. Each pairs a BEFORE and an AFTER capture, both
1280×720 air-start cockpit views (`--camera cockpit --lock-cockpit-look`)
taken after a forced Godot reimport. Cameras are identical: forward and port
side, plus aft at look-yaw ±145°, the limit. BEFORE is the cockpit GLB on
`main` at `2f900735`; AFTER is the rebuilt GLB from
`feature/0016-spitfire-ix-fuselage-closure`. See spec 0016, "Spitfire LF Mk IX
fuselage closures — 2026-12-11".

- **Aft port / aft starboard:** BEFORE, the rear fuselage is invisible and the
  fin, tailplane and tailwheel float over the terrain. AFTER, the inner rear
  decking, two frames, the crown stringer and the closing bulkhead are solid
  metal in interior grey-green. Sky shows only through the hood glazing above
  the deck. The fin is now hidden behind the razorback deck, as on the
  aircraft.
- **Forward / windscreen base:** BEFORE, sky and terrain show in the bottom few
  centimetres of the windscreen on both sides of the reflector sight. AFTER,
  the windscreen deck fairing closes that strip, and the cowling top is seen
  beyond it.
- **Port side (look-yaw 1.6 rad):** BEFORE, terrain shows behind the hood's
  rear bow at the aft edge of the view. AFTER, the side of the rear decking
  fills it. Wing, roundel, sill and hood glazing are unchanged.

These images prove the closures; they are not a texture or paint pass.
