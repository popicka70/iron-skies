# Hawker cockpit geometry-fix review

All comparison sheets are 1200 px wide. `parent` uses the pre-round cockpit
GLBs saved from `ea70c9a`; `final` uses this branch's rebuilt GLBs after a forced
Godot reimport. The 25° bank is a fixed replay state. The sun-ahead/behind
headings are 35°/215° against the fixed -35° sun yaw.

## Typhoon Mk Ib

- Ground and straight: the late sliding bubble and panel layout are unchanged.
  The final view keeps the RAF Mk II aperture centred while the lower rail,
  rudder, column, reflector and fluid-line pieces remain inside their mounts.
- Banked: the canopy, bow and sight remain aircraft-fixed while the horizon and
  airframe shadow roll together. No detached rail or line appears at the edge.
- Sun ahead/behind: the dark green finish and non-emissive dials remain readable
  by silhouette; the measurements fix placement rather than claiming a
  photoreal texture pass.
- Exterior front, front-3/4 and starboard side show the cited late bubble
  canopy. No exterior object or blueprint profile changed.

## Tempest V

- Ground and straight: the final quarter shoulders are smooth continuous
  sweeps. The black panel face, flat windscreen and Gyro Gunsight Mk II remain
  readable and the mirror is seated inside the canopy arch.
- Banked: the reflector and panel stay fixed to the aircraft, and the sloping
  horizon does not expose a floating frame, runner or windscreen mount.
- Sun ahead/behind: the clear quarters no longer show a displaced pane or
  opaque triangular sill wedge. Backlit gauge marks remain the accepted
  low-contrast limitation.
- Exterior: the old blueprint-lofted `tempest-v-exterior-*` renders with the
  exaggerated dome canopy were dropped; current 3D-model-only exterior renders
  live under `docs/media/aircraft/snapshots/tempest-v/`.
