# Tier 2 Glazed Bomber & Transport Cabins — Geometry & Framing Polish (Wave 3, Lane 3B)

Before/after visual verification and engineering metrics for the Wave 3, Lane 3B cockpit geometry and framing polish pass across the five glazed-cabin aircraft (`ju88-a4`, `he111-h16`, `a20g`, `c47`, `ju52-3m`), reviewed side-by-side against our local reference set and validated in-engine after forced Godot reimport.

## Summary of Upgrades

### Shared Glazed-Cabin Structural Polish (All 5 Aircraft)
- **Greenhouse rib & mullion refinement**: replaced simple rectangular struts with chamfered/profiled structural glazing frames carrying contrasting inner flanges, domed rivet rows along primary windscreen/greenhouse bows, riveted triangular corner gussets with flanged lightening holes, and machined overhead/sliding-window latch assemblies — all strictly flush inside exterior glazing without skin penetration.
- **Deep recessed instrument bezels & Luftwaffe color coding**: upgraded instrument rings to 9-step recessed bezels (`10.5 mm` sculpted step + chamfered lip + 4 visible corner mounting screws), plus color-coded Luftwaffe bezel rings (red RPM/boost, green coolant, brown oil, yellow fuel) across `ju88-a4`, `he111-h16`, and `ju52-3m`.
- **Sculpted fairings & consoles**: integrated floating instrument boards and overhead switch boxes into tapered riveted sheet-metal fairings with flanged lightening-hole stanchion webs, plump stitched leather glare-shield crash rolls, knurled spoked trim/friction handwheels, and gated engine control quadrant decks.

### Type-Specific Showcase Upgrades
- **`ju88-a4`**: Stepped *Steilkanzel* upper framing with riveted corner gussets and rivet strips, tapered riveted overhead radio/switch console fairing, sculpted Stuvi 5B / Revi C/12D reflector sight housing with slim folded sun-filter (`0.00/0.00 mm` sightline), gated twin Jumo 211J quadrant with knurled friction wheel, and flanged lightening-hole under-panel stanchion webs.
- **`he111-h16`**: Asymmetric *Bugkanzel* greenhouse framing with riveted corner gussets and domed rivet strips, plump stitched tan-leather overhead crash roll along the port arch with stacked port A-pillar switch boxes, tapered overhead radio/switch console with yellow emergency pull ring, sculpted Revi C/12D sight mount, gated twin Jumo 211F throttle/prop/radiator quadrant, and corrugated starboard oxygen hose.
- **`a20g`**: Diamond-quilted padded acoustic sidewall panels aft of the instrument board, sculpted leather pilot armor-seat headrest, gated twin Wright R-2600-23 power quadrant with knurled trim wheels, left & center console corrugated defroster hoses and clipped braided wiring looms, sculpted dead-center N-3B/N-6 reflector sight mount, pillar-mounted starboard magnetic compass welded to the `Armour rebate` post, vertical riveted A-pillar corner gussets, and flush overhead windscreen-header hatch latches.
- **`c47`**: Diamond-quilted acoustic sidewall insulation panels, corrugated canvas overhead port defroster duct tucked cleanly along the upper port window header with sheet-metal forward header boot and vertical drop tee manifold, detailed twin Douglas ribbed control yokes, gated aluminum center throttle/prop/mixture/carb-heat pedestal with knurled friction/trim wheels, cast center-pillar magnetic compass U-yoke & saddle, and tapered riveted overhead eyebrow switch fairing.
- **`ju52-3m`**: 3D horizontal *Wellblech* corrugated interior sidewall paneling below both side sills, tapered overhead trim/fuel-cock console fairing with yellow fuel-cock lever, sturdy warm-wood/horn-rimmed dual control wheels with wide cast-aluminum 3-spoke Y-arms and domed RLM 02 hubs, raised cast-RLM 02 arched tri-motor throttle gate cheeks with yellow/blue/red knobs, and three aft-pedestal red star *Feuerlöschhähne* handwheels.

## Verification Summary

All captures were taken in-engine at `1280×720` (`--air-start --camera cockpit --lock-cockpit-look --no-hud`, isolated `XDG_DATA_HOME`) after `godot --headless --path game --import` with `.glb.import` flags preserved (`meshes/generate_lods=false`, `gltf/embedded_image_handling=2`).

| Aircraft | Triangles | Surfaces | GLB Size | `audit_cards` | Sightline Offset | `check_cockpit_geometry.py` | Glaze Max | Frame Worst | Eye Clearance | `cockpit_smoke_test.sh` |
|---|---:|---:|---:|---|---|---|---|---|---|---|
| `ju88-a4` | 114,230 | 56 | 12.44 MiB | 78 cards, 0 problems | 0.00 / 0.00 mm | PASS (0 defects) | 4.50 mm | 24.33 mm | 250.6 mm | PASS |
| `he111-h16` | 168,328 | 57 | 15.23 MiB | 78 cards, 0 problems | 0.00 / 0.00 mm | PASS (0 defects) | 4.49 mm | 27.67 mm | 308.0 mm | PASS |
| `a20g` | 106,489 | 57 | 11.68 MiB | 80 cards, 0 problems | 0.00 / 0.00 mm | PASS (0 defects) | 4.48 mm | 23.18 mm | 121.9 mm | PASS |
| `c47` | 140,230 | 59 | 14.28 MiB | 91 cards, 0 problems | 0.00 / 0.00 mm | PASS (0 defects) | 4.49 mm | 23.10 mm | 216.8 mm | PASS |
| `ju52-3m` | 138,443 | 62 | 14.31 MiB | 93 cards, 0 problems | 0.00 / 0.00 mm | PASS (0 defects) | 4.39 mm | 20.84 mm | 263.5 mm | PASS |

- `python3 tools/check_licenses.py`: **PASS** (`All assets are registered.`)
- `dotnet test`: **PASS** (`2620 passed, 0 failed, 0 skipped`)

---

## Before / After Comparisons

### Junkers Ju 88 A-4 (`ju88-a4`)
| View | Before | After |
|---|---|---|
| Midday Forward | ![](before-ju88-a4-day.jpg) | ![](after-ju88-a4-day.jpg) |
| Night Forward | ![](before-ju88-a4-night.jpg) | ![](after-ju88-a4-night.jpg) |
| Port Console & Wall | ![](before-ju88-a4-left.jpg) | ![](after-ju88-a4-left.jpg) |
| Starboard Station | ![](before-ju88-a4-right.jpg) | ![](after-ju88-a4-right.jpg) |

### Heinkel He 111 H-16 (`he111-h16`)
| View | Before | After |
|---|---|---|
| Midday Forward | ![](before-he111-h16-day.jpg) | ![](after-he111-h16-day.jpg) |
| Night Forward | ![](before-he111-h16-night.jpg) | ![](after-he111-h16-night.jpg) |
| Port Console & Arch | ![](before-he111-h16-left.jpg) | ![](after-he111-h16-left.jpg) |
| Starboard Glazed Nose | ![](before-he111-h16-right.jpg) | ![](after-he111-h16-right.jpg) |

### Douglas A-20G-25 Havoc (`a20g`)
| View | Before | After |
|---|---|---|
| Midday Forward | ![](before-a20g-day.jpg) | ![](after-a20g-day.jpg) |
| Night Forward | ![](before-a20g-night.jpg) | ![](after-a20g-night.jpg) |
| Port Console & Quadrant | ![](before-a20g-left.jpg) | ![](after-a20g-left.jpg) |
| Starboard Console & Compass | ![](before-a20g-right.jpg) | ![](after-a20g-right.jpg) |

### Douglas C-47A Skytrain (`c47`)
| View | Before | After |
|---|---|---|
| Midday Forward | ![](before-c47-day.jpg) | ![](after-c47-day.jpg) |
| Night Forward | ![](before-c47-night.jpg) | ![](after-c47-night.jpg) |
| Port Sidewall & Duct | ![](before-c47-left.jpg) | ![](after-c47-left.jpg) |
| Pedestal & Co-Pilot Station | ![](before-c47-right.jpg) | ![](after-c47-right.jpg) |

### Junkers Ju 52/3m (`ju52-3m`)
| View | Before | After |
|---|---|---|
| Midday Forward | ![](before-ju52-3m-day.jpg) | ![](after-ju52-3m-day.jpg) |
| Night Forward | ![](before-ju52-3m-night.jpg) | ![](after-ju52-3m-night.jpg) |
| Port Wellblech & Console | ![](before-ju52-3m-left.jpg) | ![](after-ju52-3m-left.jpg) |
| Trimotor Pedestal & Co-Pilot | ![](before-ju52-3m-right.jpg) | ![](after-ju52-3m-right.jpg) |
