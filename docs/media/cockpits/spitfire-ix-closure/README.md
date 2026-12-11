# Spitfire fuselage closures (LF Mk IX, F Mk XIVe)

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

## Spitfire F Mk XIVe (`feature/0016-spitfire-xiv-spine-closure`)

Same air-start and look angles. The `--seat-height 0.58` shots use the lowest
seat, and BEFORE is the XIVe cockpit GLB on `main` at `159a0582`.

- **Tail-root zoom (aft starboard, default seat):** BEFORE, a dark slit with
  sky flecks runs under the spine crest at the tail root. That is the open
  `FuselageRear` seen past the turtledeck, which was capped 1.1 cm below the
  crown. AFTER, the deck meets the exterior spine with no gap.
- **Low-seat zoom (aft starboard, seat 0.58 m):** BEFORE, sky shows under the
  deck behind the headrest. AFTER, the rear fuselage closing bulkhead fills it.
- **Full aft, low-seat and forward sheets:** these are otherwise unchanged; the
  defects are a few pixels at 1280×720 and show only in the zooms. Forward is a
  control.
