# Cockpit Reference Research — All 26 Iron Skies Aircraft

**Status:** Complete research pass (26/26 aircraft dossiers); implementation not started  
**Date:** 2026-12-17  
**Related:** [`instrument-behaviour.md`](instrument-behaviour.md) · [`../../specs/0016-photoreal-cockpits.md`](../../specs/0016-photoreal-cockpits.md) · [`../il2-bos-cockpit-reference-study.md`](../il2-bos-cockpit-reference-study.md) · [`../../art/aircraft-references.md`](../../art/aircraft-references.md)

---

## 1. Purpose

This study tested the owner's concern that many shipped Iron Skies cockpits are "totally wrong" by collecting **primary cockpit evidence** for every flyable aircraft: PD/CC0/CC BY photos, original flight manuals and pilot's notes, explicit cockpit diagrams and panel keys, PD training-film frames/clips, and specific instrument-behaviour rules.

Research only: **no cockpit geometry, atlas, shader, or gameplay code was changed.**

## 2. Copyright & Usage Boundary

All new research material is stored locally under the git-ignored directory `reference-photos/cockpit-research/<aircraft>/`; it is **never committed**.

- `photos/` — PD, CC0, or CC BY photos (99 files). Attribution fields are in `reference-photos/cockpit-research/manifest.json`.
- `manuals/` — primary wartime manuals/pilot's notes and PD OCR text extracts (30 PDFs + 6 text extracts).
- `diagrams/` — cropped/rendered cockpit plates, instrument-panel keys, and control layouts from those manuals (94 images).
- `video-frames/` — 33 keyframes from four PD USAAF training films.
- `videos/` — 9 short cockpit clips cut from those films.
- `reference-only/` — 49 photos plus 6 copyrighted/secondary/uncertain documents. These include original Luftwaffe instrument-panel photos from DeutscheLuftwaffe.de, CC BY-SA photos, GFDL, personal-use translations, and modern DCS/manual PDFs. **They are local visual study only; never copy, trace, sample, redistribute, or use them as asset input (ADR-0015).**
- Existing proprietary IL-2 Great Battles references remain under `reference-photos/il2-bos-cockpits/<id>/` and are not duplicated here.

`reference-photos/cockpit-research/manifest.json` records file path, source URL, author, licence, description, and usability note for every kept item, plus an exclusion log (`excluded`).

## 3. Fleet Summary

| Aircraft | Open photos | Reference-only | Manuals / extracts | Diagrams | Frames / clips | Study confidence / headline finding |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [`spitfire-mk9`](spitfire-mk9.md) | 7 | 0 | 1 | 2 | 0 / 0 | High — closest current cockpit; verify late Mk IXe gyro-sight fit and a few panel items |
| [`spitfire-mk14`](spitfire-mk14.md) | 1 | 0 | 1 | 3 | 0 / 0 | Good — primary Fig. 1 key exposes wrong fuel-pressure gauge, missing voltmeter/tab indicator |
| [`bf109-g6`](bf109-g6.md) | 1 | 5 | 1 | 0 | 0 / 0 | Medium — original G panel photos + Finnish guide; generic 18-dial layout misses AFN-2/flow details |
| [`bf109-k4`](bf109-k4.md) | 2 | 2 | 1 | 2 | 0 / 0 | High — exact Part 9A text; current ASI range/scale and missing gauges are demonstrable |
| [`fw190-a8`](fw190-a8.md) | 0 | 7 | 1 | 7 | 0 / 0 | Medium — A-1 primary layout + original A-8 Spant 3 (ref-only); no A-8 primary manual |
| [`fw190-d9`](fw190-d9.md) | 4 | 1 | 0 | 0 | 0 / 0 | Medium — NMUSAF photos + DCS secondary only; no primary D-9 manual |
| [`p51d-25`](p51d-25.md) | 6 | 1 | 2 | 3 | 0 / 0 | High — AN 01-60JE-1 Fig. 2 key vs generic split engine gauges |
| [`p47d-25`](p47d-25.md) | 2 | 0 | 2 | 4 | 7 / 2 | High — Fig. 37 key; extra G-meter/ammeter, one missing turn indicator, K-14/N-9 contradiction |
| [`p38j`](p38j.md) | 10 | 0 | 3 | 3 | 0 / 0 | High — Fig. 8 key; missing suction/carb-temp/ammeters/second fuel gauge |
| [`typhoon-1b`](typhoon-1b.md) | 1 | 2 | 1 | 2 | 0 / 0 | Medium — AP 1804A plates + CC0 1944 photo + CC BY-SA refs; sight mark needs check |
| [`tempest-v`](tempest-v.md) | 0 | 0 | 1 | 4 | 0 / 0 | Medium — AP 2458C panel + key; no usable open interior photo yet; warning lights/clock wrong |
| [`mosquito-fb6`](mosquito-fb6.md) | 0 | 0 | 1 | 2 | 0 / 0 | Medium — AP 2019E cockpit-centre key; no open interior photo yet |
| [`bf110-g4`](bf110-g4.md) | 1 | 6 | 0 | 0 | 0 / 0 | Low–Medium — original G-4 panel refs; radar scope misplaced on pilot panel; no primary manual |
| [`me262-a1a`](me262-a1a.md) | 3 | 11 | 2 | 0 | 0 / 0 | Medium — handbooks text + NMUSAF/ref panel photos; EZ 42 placard mismatches Revi hardware |
| [`ar234-b2`](ar234-b2.md) | 1 | 0 | 3 | 4 | 0 / 0 | High — exact Abb. 80/Teil 9A text; tach ranges, gas pressure, clock placement wrong |
| [`ju88-a4`](ju88-a4.md) | 8 | 6 | 1 | 8 | 0 / 0 | Low–Medium — Teil 1 structure only; near-clone of He 111 panel; Lotfe mark unverified |
| [`he111-h16`](he111-h16.md) | 1 | 5 | 1 | 7 | 0 / 0 | Medium — Teil 9A panel photo/key; current panel is generic Ju 88 twin |
| [`b17g`](b17g.md) | 7 | 0 | 3 | 3 | 9 / 2 | High — Fig. 20 split pilot/co-pilot panel + 1943 film; current single generic board |
| [`b24j`](b24j.md) | 15 | 2 | 1 | 6 | 0 / 0 | Medium — D-manual fallback + many photos; current 30-dial list is B-17G clone |
| [`b25j`](b25j.md) | 4 | 0 | 2 | 5 | 9 / 2 | High — Fig. 18 key + film; multiple fuel/aux gauges and warning indicators omitted |
| [`b26b`](b26b.md) | 3 | 0 | 1 | 1 | 8 / 3 | Medium — manual + Flak-Bait + film; generic B-25 twin panel, panel key still to index |
| [`a20g`](a20g.md) | 3 | 0 | 1 | 8 | 0 / 0 | High — 3 USAF cockpit photos + interior arrangement plates; generic twin panel |
| [`c47`](c47.md) | 3 | 0 | 2 | 7 | 0 / 0 | High — TO 1C-47-1 main-panel key; single-pilot instrument set vs dual-pilot aircraft |
| [`lancaster-b1`](lancaster-b1.md) | 6 | 1 | 1 | 3 | 0 / 0 | Medium — PNs pilot + flight-engineer panels; current single board is Halifax clone |
| [`halifax-b3`](halifax-b3.md) | 3 | 0 | 1 | 5 | 0 / 0 | High — Fig. 1/8 panel keys + AWM panel photo; current board is Lancaster clone |
| [`ju52-3m`](ju52-3m.md) | 7 | 6 | 2 | 5 | 0 / 0 | High — Betriebsanleitung Fig. 22 exact list; many invented/missing gauges |

**Library totals:** 99 open photos, 55 reference-only items (49 photos + 6 restricted documents), 30 manual PDFs + 6 text extracts, 94 diagram images, 33 video frames, 9 clips; 39 candidate files explicitly excluded (exteriors, people-only shots, wrong variants, obstructed views, a wargame PDF, modern glass-cockpit Ju 52 photos).

## 4. Headline Findings (Why the Cockpits Read as "Wrong")

1. **Cloned generic panels.** `b17g` and `b24j` share an identical 30-dial list; `lancaster-b1` and `halifax-b3` share an identical 30-dial list; `he111-h16` and `ju88-a4` share almost the same 24-dial list; `b25j`, `b26b`, `c47`, and `a20g` reuse a 25–27-dial USAAF twin template. The manuals show structurally different panels: B-17 has split pilot/co-pilot panels; Lancaster/Halifax have separate flight-engineer panels; Ju 52 has a unique 24-item board with two altimeters, Kurszeiger/Kursgeber, brake and fire-extinguisher pressures.
2. **Wrong instrument ranges and units.** Bf 109 K-4 handbook specifies 100–900 km/h ASI, but the current K-4 inherits the G-6 100–750 face. Ar 234 Jumo 004 tachometers are two-range switchable 400–2000 / 3000–15000 rpm; current faces show ×1000 0–12. Ar 234 injection pressure is 0–60 atü, gas pressure 0–1 atü; current omits gas pressure and labels kg/cm². Fw 190 A-8 DCS secondary notes an overlapping 0–750/900 km/h ASI; current FW190 face stops at 700.
3. **Missing or mislocated instruments.** B-17/B-24 lack autopilot/PDI/separate engine pressure gauges; B-25/B-26 lack multiple fuel-tank, brake-pressure, and warning indicators; C-47 uses a single pilot's ASI/altimeter where the manual has dual pilot/co-pilot sets; Spitfire XIV lacks the voltmeter and elevator-tab indicator and turns a fuel-pressure warning light into a gauge; Tempest lacks fuel-pressure and power-failure warning lights; Ar 234 puts the Borduhr on the panel although the manual mounts it on the control column; Ju 52 lacks Kurszeiger/Kursgeber, second altimeter, brake/fire pressures and outside-air temp while adding unlisted boost/voltmeter dials.
4. **Wrong sight/variant fit.** P-47D-25 models K-14A hardware but its atlas labels the face `N-9`. Spitfire XIV geometry comments say G.G.S. Mk IID while the placard says `GYRO GUNSIGHT MK IIE`; Tempest also uses `Mk IIE` without primary confirmation. Me 262 placard mentions EZ 42 but only Revi 16B is modelled. Bf 110 G-4 puts a `FuG 220 SN-2` scope on the pilot's panel; original G-4 panel photos show no CRT there (radar display belongs to the radar operator's station).
5. **Missing crew stations.** Lancaster/Halifax flight-engineer panels, B-17 co-pilot auxiliary panel, C-47 co-pilot/autopilot instruments, and Bf 110 rear radar operator station are not represented by the current single-board builders.

Some of these are visual/layout issues; several (ranges, units, missing gauges, sight marks, radar placement) are factual instrument-fit errors that a cockpit rebuild can fix directly from the sources collected here.

## 5. How the Material Was Collected & Audited

- **Manuals:** Air Ministry pilot's notes (Spitfire, Typhoon, Tempest, Mosquito, Lancaster, Halifax), USAAF T.O./AN flight operating instructions (P-51D, P-47D, P-38, B-17, B-25, B-26, A-20G, C-47), Luftwaffe Flugzeug-Handbücher/Bedienungsvorschriften (Bf 109 G-4/K-4, Fw 190 A-1, He 111 H-16, Ju 88 A-4 Teil 1, Ju 52, Ar 234 B-2, Me 262 A-1), plus PD OCR text editions on archive.org.
- **Photos:** Wikimedia Commons category/targeted searches (PD/CC0/CC BY kept in `photos/`; CC BY-SA/GFDL moved to `reference-only/`), NMUSAF public-domain photos retrieved via Wayback snapshots where `media.defense.gov` returned 403, and USAF historical photos. Every candidate was visually audited; exteriors, people-only shots, blocked views, wrong variants, and modern glass-cockpit restorations were excluded.
- **Videos:** four PD USAAF training films from archive.org (`How to Fly the B-17: Flight Operations`, `How to Fly the P-47: Pilot Familiarization`, `How to Fly the B-25`, `How to Fly the B-26`), sampled at 1 frame / 5 s, then keyframes and short cockpit clips cut into the local library. Links for additional PD/restricted films are recorded per dossier.
- **Verification gaps:** B-24J exact AN 01-5EE-1 manual, primary Fw 190 A-8/D-9 manuals, Bf 110 G-4 flight manual, Ju 88 A-4 Teil 9A panel key, Bf 109 G-6/K-4 exact panel keys, a usable Tempest V interior photo, a Mosquito FB VI interior photo, and a Lancaster/Halifax flight-engineer-panel open photo remain open. These are listed in each dossier rather than filled with guesses.

## 6. Dossiers

- **RAF / Commonwealth:** [`spitfire-mk9`](spitfire-mk9.md), [`spitfire-mk14`](spitfire-mk14.md), [`typhoon-1b`](typhoon-1b.md), [`tempest-v`](tempest-v.md), [`mosquito-fb6`](mosquito-fb6.md), [`lancaster-b1`](lancaster-b1.md), [`halifax-b3`](halifax-b3.md)
- **Luftwaffe:** [`bf109-g6`](bf109-g6.md), [`bf109-k4`](bf109-k4.md), [`fw190-a8`](fw190-a8.md), [`fw190-d9`](fw190-d9.md), [`bf110-g4`](bf110-g4.md), [`me262-a1a`](me262-a1a.md), [`ar234-b2`](ar234-b2.md), [`ju88-a4`](ju88-a4.md), [`he111-h16`](he111-h16.md), [`ju52-3m`](ju52-3m.md)
- **USAAF:** [`p51d-25`](p51d-25.md), [`p47d-25`](p47d-25.md), [`p38j`](p38j.md), [`b17g`](b17g.md), [`b24j`](b24j.md), [`b25j`](b25j.md), [`b26b`](b26b.md), [`a20g`](a20g.md), [`c47`](c47.md)

All dossiers use the same structure: primary-source findings, current Iron Skies builder audit, and gaps. Instrument-specific behaviour and ranges are consolidated in [`instrument-behaviour.md`](instrument-behaviour.md).
