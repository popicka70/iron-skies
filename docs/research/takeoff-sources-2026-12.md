# Take-off sources for the four open flight-model aircraft (spec 0011 column 5)

Date: 2026-12-05. Worktree `iron-skies-wt/takeoff-sources`, branch `docs/takeoff-sources`.
Research only — no game data changed.

Scope: published take-off data for **spitfire-mk14** (Spitfire F.Mk XIVe),
**mosquito-fb6** (Mosquito FB.Mk VI), **a20g** (A-20G Havoc) and **p38j**
(P-38J Lightning), the four types whose spec 0011 flight-model column is open
because no matched published take-off figure was known. For each type: one
table of every figure found (exact quote, URL, weight, flaps, power, wind,
runway, distance endpoint, primary vs secondary), then a best-match line
against the current model numbers in that aircraft's `validation.md` and a
verdict on whether conditions match closely enough for the ±10 % gate.

## Method and source rules

- **Primary** sources: pilot's notes / flight operating instructions,
  A&AEE / RAE / AFDU / USAAF Wright Field test reports, and official
  aircraft data cards (the "SECRET … Card No. …" sheets). Secondary sources
  (reference websites, books without citation, games) are marked and are
  **not usable for the gate**.
- Scanned documents were read with RapidOCR (no image reading available in
  this session). Quotes are transcribed from OCR; obvious OCR artefacts are
  marked. Where a value's row attribution was ambiguous (both Mosquito data
  cards, the Spitfire data card), the page was re-OCRed with bounding boxes
  and the value↔row pairing was confirmed by coordinates. OCR provenance is
  noted per row; treat OCR quotes as one reading, cross-check before quoting
  them elsewhere.
- Every URL below was re-verified HTTP 200 on 2026-12-05, except where a row
  says otherwise (migflug.com returns 403 to direct fetches; its text was
  obtained from search-engine snippets of the same page and is flagged).
- Conversions: 1 yd = 0.9144 m; 1 lb = 0.45359237 kg. "50 ft" obstacle ≈
  15.24 m, i.e. the same endpoint as the harness's 15 m AGL gate.
- Gate: a published figure only closes the ±10 % gate if weight, flap
  setting, power setting, wind, runway surface and distance endpoint are
  matched or close enough that the residual is explainable.

## Summary

| Aircraft | Sim figure (validation.md) | Best primary figure found | Δ distance | ±10 % gate? |
| --- | --- | --- | --- | --- |
| spitfire-mk14 | 626 m to 15 m @ 3,700 kg (lift-off 341 m @ 41.6 m/s) | 590 yd = 539.5 m over 50 ft @ 8,488 lb (data card 2) | +16.0 % | **No** — endpoint matches but weight +4 % and flap/wind/power not given on the card |
| mosquito-fb6 | 738 m to 15 m @ 8,150 kg flaps up (lift-off 489 m @ 56.6 m/s) | 795 yd = 726.9 m over 50 ft @ 21,462 lb max wt, 3,000 rpm +14 lb (data card 3(b)); 840 yd = 768.1 m card 3(a) | +1.5 % / −3.9 % | **No** — distances close but card weight +19.4 % and boost/power differ; nearest primary anchor found |
| a20g | 1,181 m to 15 m @ 10,944 kg flaps up calm (lift-off 859 m @ 59.6 m/s) | **none** — no primary take-off distance located | — | **No** — column 5 stays open |
| p38j | 1,153 m / 30 s to 15 m @ 7,938 kg 50 % flap (sustained lift-off 915 m @ 65.8 m/s) | **none primary** — Wright Field reports qualitative only ("short ground run"); 610 m figure is secondary | — | **No** — column 5 stays open |

---

## 1. Spitfire F.Mk XIVe — `spitfire-mk14`

Current model (`game/assets/aircraft/spitfire-mk14/validation.md`): 3,700 kg
(8,157 lb); `--takeoff-test` lift-off 341 m @ 41.6 m/s, 626 m to 15 m
(hash `F11290E35B735CA0`). The validation already notes the 590 yd card
figure as unmatched.

| Source (class) | Exact text | Where | Weight | Flaps | Power | Wind | Runway | Endpoint |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Spitfire XIV Aircraft Data Sheet, card No. 2, dated "28.9" (year not legible on the card) — official data card, primary doc, third-party reproduction ("Courtesy of Neil Stirling" site banner); OCR | "Take off over 50 ft.（Max.wt.)590 / yds" → *Take off over 50 ft. (Max. wt.) 590 yds*; WEIGHTS block: "Maximum lb. 8,488"; ENGINE: "GRIFFON 65 … Power max b.h.p. M.2,050 S.1,780" | <https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_Perf_Test_files/Spitfire_XIV_ADC.jpg> (image; index page below) | 8,488 lb max (3,850 kg); mean 7,923; light 7,358 | not given | not given on the take-off row (card lists Griffon 65 max power only) | not given | not given | over 50 ft obstacle (= 15 m gate) |
| A.P. 1565T, Spitfire XIV/XIX Pilot's Notes — primary doc; scan reached via a DocDroid signed URL that has since expired (PDF kept locally, OCR'd); **no citable URL** | §37 Take-off: "+12 lb./sq.in. boost may be used on becoming airborne, but +9 lb./sq.in. is sufficient for a normal take-off."; §49 engine data: "MAX. TAKE-OFF … 2,750 +12", "COMBAT … 2,750 +18 … 5 MINS. LIMIT" | local OCR of scanned A.P. 1565T (DocDroid link expired 2026-12-05) | not given | not given on take-off row | +9 lb normal, +12 lb max take-off, +18 lb combat 5 min | — | — | **no distance anywhere in the notes** |
| Supermarine Works level-speed page, 10 Sep 1943 (index) — primary doc reproduction | "At the all up weight for the Spitfire XIV i.e. 8400 lb. and at 18 lb/sq.in. and 2750 r.p.m., the results are: (a) Maximum level speed in F.S. gear, 447 m.p.h. at 25600 ft." | <https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_Perf_Test.html> | 8,400 lb | — | 18 lb / 2,750 rpm | — | — | level speed only |
| A&AEE report on JF.319, 27 Oct 1943 (climb and level speed, position error) — primary doc, scanned PDF | climb/level-speed results only | index page above → "View Report Here" (scanned PDF) | 8,400 lb (per Supermarine summary above) | — | combat rating | — | — | **no take-off run** |
| AFDU tactical trials RB.179 — primary doc, HTML reproduction | handling/swing notes only | <https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_AFDU_Tactical_Trials.html> | — | — | — | — | — | **no take-off run** |
| RB.141 handling trials — primary doc, HTML reproduction | "2.2. Loading. The aircraft was flown at a take-off weight of 8490 lb. … 4.22 Stalls. The stalling speeds obtained were: Flaps and undercarriage up 87 mph ASI Flaps and undercarriage down 75 mph ASI" | <https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_Perf_Test.html> → "RB.141 Handling Trials" | 8,490 lb | up / down (stall only) | — | — | — | **stall speeds only, no take-off run** |

**Best match vs model.** The only published take-off distance is the data
card's **590 yd = 539.5 m over 50 ft at 8,488 lb (3,850 kg)**. The sim runs
626 m to the 15 m gate at 3,700 kg: endpoint matches (50 ft ≈ 15 m), weight
is +4.0 % on the card, but the card gives no flap, wind, runway or power
setting, and the sim result is **+16.0 %** longer than the card despite
being 4 % lighter. Conditions are therefore *not* matched closely enough for
the ±10 % gate; the card remains the nearest anchor and column 5 stays open
unless a run can be reproduced at card conditions. (The A.P. 1565T confirms
+9/+12 lb boost take-off practice but carries no distance.)

---

## 2. Mosquito FB.Mk VI — `mosquito-fb6`

Current model (`game/assets/aircraft/mosquito-fb6/validation.md`): 8,150 kg
(17,968 lb) clean spawn, flaps up; lift-off 489 m @ 56.6 m/s, 738 m to 15 m
(20 s, 66.2 m/s); take-off power 1,620 hp per engine (+18 lb / 3,000 rpm per
A&AEE HJ679).

| Source (class) | Exact text | Where | Weight | Flaps | Power | Wind | Runway | Endpoint |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Aircraft Data Card No. 3(a), Mosquito B.Mk.IV, Merlin 21 — official data card ("SECRET … THIS CARD CANCELS AND SUPERSEDES ALL PREVIOUS CARDS"), primary doc, third-party reproduction; OCR, row pairing box-confirmed | "Take off over 50 ft.（3,000 r.p.m.and 121bs) … 840 yds" → *Take off over 50 ft. (3,000 r.p.m. and 12 lb) — 840 yds*; WEIGHTS: "Maximum lb. 21,462"; "Landing over 5O ft.（Light wt.）yds 860" | <https://www.wwiiaircraftperformance.org/mosquito/Mosquito_MkIV-merlin21_ads.jpg> (index: <https://www.wwiiaircraftperformance.org/mosquito/mosquito.html>) | 21,462 lb max (9,735 kg); mean 18,390; light 15,318 | not given on take-off row | 3,000 rpm, +12 lb boost | not given | not given | over 50 ft obstacle |
| Aircraft Data Card No. 3(b), Mosquito B.Mk.IV, Merlin 23 — same class; OCR, box-confirmed | "Take off over 50 ft （3,000r.pm.+141b） Max.wt.） yds 795" → *Take off over 50 ft (3,000 r.p.m. +14 lb) (Max. wt.) — 795 yds*; "Landing over 5O ft.（Light wt.)yds 860" | <https://www.wwiiaircraftperformance.org/mosquito/Mosquito_MkIV_ads.jpg> | 21,462 lb max (9,735 kg), stated on the row | not given on take-off row | 3,000 rpm, +14 lb boost | not given | not given | over 50 ft obstacle |
| A.P. 2019E&F (Mosquito Pilot's Notes), §40 Take-off, printed page 27 (scan page 17) — primary doc, scanned PDF, OCR | §40(v): "Safety speed at a weight of approximately 17,000 lb, flaps up or 15° down at +9 lb./sq.in. boost is 155 knots. At 18 lb./sq.in. boost it is 170 knots. These speeds however, may vary considerably with individual aircraft."; §40 procedure: "Open the throttles slowly, checking any tendency to swing by coarse use of the rudder and by differential throttle movement." | <https://stephentaylorhistorian.com/wp-content/uploads/2020/04/mosqito-fb-6.pdf> | ~17,000 lb (safety-speed row only) | up or 15° down | +9 or +18 lb | — | — | **speeds only, no distance** |
| A.P. 2019 Part III Operating Data (image) — primary doc reproduction, OCR | engine limitation table only (boost/rpm/temps per engine) | <https://www.wwiiaircraftperformance.org/mosquito/mosquito-vi-pilot-notes-op-data.jpg> | — | — | limits only | — | — | **no distance** |
| A&AEE report HJ679, Mosquito FB.Mk VI (2 Merlin 25s), 19 Sep 1943 — primary doc, scanned PDF, OCR | cover report list: "3rd Part of A.&A.E.E./767e — H.J.662/G — Take-off trials."; engine table: "Take-off (1000 ft or 5 min) 3000 +18 M.S."; §2.3: "Loading I — 21,020 lb — Auxiliary drop tanks on (Normal Service load)" | <https://www.wwiiaircraftperformance.org/mosquito/hj679.pdf> | 21,020 lb (loading I) | — | +18 lb / 3,000 rpm take-off rating | — | — | **no take-off run in this report** (the dedicated take-off-trials part, H.J.662/G, is not digitised — see below) |
| A&AEE report HX809, Mosquito FB.Mk VI (Merlin 25s), 1 Feb 1944 — primary doc, scanned PDF | level-speed performance only | <https://www.wwiiaircraftperformance.org/mosquito/hx809.pdf> | — | — | — | — | — | **no take-off run** |
| AFDU Mosquito VI tactical trials — primary doc, scanned PDF, OCR | handling/tactics narrative and time-based procedure tables; no distance figures | <https://www.wwiiaircraftperformance.org/mosquito/Mosquito-VI-tactical.pdf> | — | — | — | — | — | **no take-off run** |
| migflug.com Mosquito page — **secondary — not usable for the gate**; direct fetch 403, text via search snippet | "Takeoff run 430 m (1,410 ft) — hard runway at operational weight; grass and full load lengthen it appreciably" | <https://migflug.com/aircraft/de-havilland-mosquito> (403 to direct fetch) | "operational weight" (unspecified) | not given | not given | hard runway | not given | ground run (unspecified endpoint) |

**Best match vs model.** New find: the two B.Mk.IV data cards carry the
first primary take-off distances located for the type — **795 yd = 726.9 m**
(Merlin 23 card, max weight, 3,000 rpm +14 lb) and **840 yd = 768.1 m**
(Merlin 21 card, 3,000 rpm +12 lb), both *over 50 ft*, i.e. the same
endpoint as the sim's 15 m gate. The sim's 738 m at 8,150 kg flaps up is
+1.5 % vs card 3(b) and −3.9 % vs card 3(a) — inside ±10 % on distance —
**but** the cards are at 21,462 lb (9,735 kg) max weight, +19.4 % over the
sim spawn weight, at lower boost (+12/+14 lb vs the sim's +18 lb / 3,000 rpm
setting), and on the bomber B.Mk.IV card rather than the FB.VI. Conditions
are therefore not matched closely enough for the gate; the sim is
nevertheless *conservative* relative to these anchors (it takes a longer
run than a heavier aircraft's published card figure). The dedicated A&AEE
take-off-trials report (3rd part of A.&A.E.E./767e, H.J.662/G, the prototype
FB.VI — written off in a take-off accident on 30 Jul 1942) is not among the
digitised reports; column 5 stays open until it or an equivalent is found.

---

## 3. A-20G Havoc — `a20g`

Current model (`game/assets/aircraft/a20g/validation.md`): 10,944 kg
(24,127 lb), flaps up, calm; first sustained lift-off 859 m @ 59.6 m/s,
1,181 m / 33 s to 15 m @ 67.7 m/s; the only qualitative anchor is the pilot
account "flew herself off at about 110 miles per hour" (49.2 m/s), against
which lift-off is +21.1 %.

| Source (class) | Exact text | Where | Weight | Flaps | Power | Wind | Runway | Endpoint |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T.O. 01-40AL-1, *Pilot's Flight Operating Instructions for A-20G-1-DO*, 10 Mar 1943 — primary doc; **listed but paywalled** (AirCorps Library membership) — not examined | listing: "Pilot's Flight Operating Instructions for A-20G-1-DO 10-Mar-1943 T.O. No. 01-40AL-1" | <http://app.aircorpslibrary.com/aircraft/douglas-a-20-havoc> | — | — | — | — | — | **not accessible** |
| T.O. 01-40-1, *Pilot's Flight Operating Instructions for A-20G, A-20J Series, P-70A-2 and P-70B-2*, 10 Nov 1944 — primary doc; same paywalled listing — not examined | listing: "… 10-Nov-1944 T.O. No. 01-40-1" | same AirCorps Library page | — | — | — | — | — | **not accessible** |
| AN 01-40AL power-plant section transcription (airpages.ru) — reproduction of a primary doc | "This airplane is equipped with two 14-cylinder Wright Model R-2600-23 engines … Each engine produces 1600 brake horsepower at sea level take-off at 2400 rpm." | <https://airpages.ru/eng/mn/b20_20.shtml> | — | — | 1,600 bhp SL take-off, 2,400 rpm | — | — | **no distance** |
| Memorandum Report on A-20B No. 41-2671, *Acceptance Performance Tests* (Air Corps Materiel Division, 1941) — primary doc, scanned PDF, OCR (4 pp.) | acceptance power/weight checks only; no take-off run, climb or distance tables | <https://www.wwiiaircraftperformance.org/A-20/A-20B_41-2671_PHQ-M-19-1309-A.pdf> | A-20B (wrong variant) | — | — | — | — | **no take-off data** |
| 1944 Aircraft Year Book (AIAA), 728 pp. — secondary; checked in full | no A-20G performance/take-off table (narrative and production statistics only) | <https://www.aia-aerospace.org/wp-content/uploads/the-1944-aircraft-year-book.pdf> | — | — | — | — | — | **no take-off data** |
| historyofwar.org A-20G statistics — **secondary — not usable for the gate** | "Normal take off weight: 24,000 lb; Maximum takeoff weight: 27,200 lb" (weights only) | <https://www.historyofwar.org/articles/weapons_douglas_A-20G_havoc.html> | 24,000 / 27,200 lb | — | — | — | — | **weights only, no run** |
| MotoArt PlaneTags first-person account (already cited in validation.md) — **secondary — not usable for the gate** | an A-20 "flew herself off at about 110 miles per hour" | <https://planetags.com/blogs/planetags-blog/howard-hughes-a20g-havoc-a-tough-and-dependable-airplane> | unspecified | none called for | — | — | — | qualitative lift-off speed only |

**Best match vs model.** **None.** No primary take-off distance for the
A-20G exists in anything publicly reachable: the two flight manuals that
would carry one (01-40AL-1, 01-40-1) are paywalled at AirCorps Library, the
only digitised Wright Field A-20 report is an A-20B acceptance test with no
take-off content, and the AN 01-40AL transcription gives power ratings but
no run. The 1,181 m / 859 m sim figures remain unanchored and the 59.6 m/s
sustained lift-off stays +21.1 % over the qualitative 110 mph account.
Column 5 stays open.

---

## 4. P-38J Lightning — `p38j`

Current model (`game/assets/aircraft/p38j/validation.md`): 7,938 kg
(17,500 lb), 50 % flap; first unstick candidate 599 m @ 54.6 m/s (transient
hop), sustained lift-off 915 m @ 65.8 m/s, 1,153 m / 30 s to 15 m @ 70.5 m/s.
The validation's withdrawn comparison cited a "610 m published ground roll";
its source is traced below.

| Source (class) | Exact text | Where | Weight | Flaps | Power | Wind | Runway | Endpoint |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lockheed P-38H/J/L *Pilot's Flight Operating Instructions* (TO 01-75FF-1 family), scanned PDF with text layer — primary doc | p. 39 Specific Engine Flight Chart (P-38J, V-1710-89/91, Grade 100/130): "MILITARY 3000 54 1425" (rpm / in Hg / hp); p. 41 Operating Limits Using Grade 91 Fuel: "TAKE-OFF 47 3000 1325 AUTO RICH SEA LEVEL 5" (in Hg / rpm / hp / min); §10 Take-off (p. 29) and p. 31: "Refer to the Take-off, Climb and Landing Chart in Section III" — **the chart is a graphic fold-out and is not present in this scan** | <https://www.theshermantank.com/wp-content/uploads/2015/12/PilotsFlightOperatingInstruction-for-Army-Models-P-38H-J-L-1-L-5-and-F-5b.pdf> | — | chart missing | 54 in Hg / 3,000 rpm / 1,425 hp (Gr. 100/130); 47 / 3,000 / 1,325 (Gr. 91) | — | — | **no distance in the scanned manual** |
| Wright Field Flight Test Engineering Branch, Memo Report Eng-47-1706-A, *Flight Tests of a P-38J Airplane* (42-67869), 4 Feb 1944 — primary doc, HTML reproduction | "The airplane takes off after a short ground run and has a steep initial angle of climb."; "gross weight at take-off of 16,597 pounds" | <https://www.wwiiaircraftperformance.com/org/p-38/p-38-67869.html> | 16,597 lb | not given | — | — | — | **qualitative only** |
| Wright Field Memo Report Eng-47-1771-A, *Flight Tests on the Lockheed P-38J Airplane, AAF No. 43-28392, Using 44-1 Fuel*, 5 Jul 1944 — primary doc, HTML reproduction | "Flaps are not necessary for take-off except for a very short ground roll."; "gross weight at take-off of 17,363 lbs." | <https://www.wwiiaircraftperformance.com/org/p-38/p-38-28392.html> | 17,363 lb | flaps not necessary | — | — | — | **qualitative only** |
| Wright Field Memo Report Eng-47-1656-A (P-38J 43-13563) and addendum — primary doc, scanned PDFs, OCR | no take-off distance (speed/climb/props content) | <https://www.wwiiaircraftperformance.com/org/p-38/p-38_files/P-38J_43-13563_Eng-47-1656-A.pdf>, <https://www.wwiiaircraftperformance.com/org/p-38/p-38_files/P-38J_43-13563_Eng-47-1656-A-add1.pdf> | — | — | — | — | — | **no distance** |
| AAF memo, *Additional Performance of P-38J Airplanes*, 11 Mar 1944 — primary doc, scanned PDF, OCR | speed/climb table only (P-38J vs P-38K) | <https://www.wwiiaircraftperformance.com/org/p-38/p-38_files/P-38J_performance_11march44.pdf> | — | — | — | — | — | **no distance** |
| migflug.com P-38 page — **secondary — not usable for the gate**; direct fetch 403, text via search snippet; the source of the "610 m" figure in the validation changelog | "Takeoff run 610 m (2,000 ft) ground roll at loaded weight" | <https://migflug.com/aircraft/p-38-lightning> (403 to direct fetch) | "loaded weight" (unspecified) | not given | not given | not given | not given | ground roll (endpoint unspecified) |
| ultimatespecs.com P-38 page — **secondary — not usable for the gate** | "Takeoff distance: 2198.16 feet / 670 meters" at "Maximum takeoff weight: 21601 lbs / 9798 kg" | <https://www.ultimatespecs.com/aircraft-specs/lockheed-martin-aeronautics/lockheed-martin-aeronautics-p-38-lightning-1939> | 21,601 lb max | not given | not given | not given | not given | unspecified |

**Best match vs model.** **No primary run exists.** Every digitised Wright
Field P-38J report describes take-off only qualitatively ("short ground
run", "flaps are not necessary … except for a very short ground roll"), and
the pilot's-notes distance chart is a fold-out absent from the scanned
manual. The "610 m (2,000 ft) ground roll at loaded weight" quoted in the
validation changelog traces **only** to migflug.com — a secondary reference
site with no citation, returning 403 to direct fetch; it is not usable for
the gate, and it matched only the sim's transient 599 m first hop (−1.8 %),
a comparison the validation already withdrew. Column 5 stays open.

---

## Documents identified but not accessible

1. **T.O. 01-40AL-1** (*Pilot's Flight Operating Instructions for A-20G-1-DO*,
   10 Mar 1943) and **T.O. 01-40-1** (A-20G/A-20J/P-70, 10 Nov 1944) —
   listed in the AirCorps Library catalogue
   (<http://app.aircorpslibrary.com/aircraft/douglas-a-20-havoc>) but behind
   a paid membership; not examined.
2. **A&AEE 3rd Part of A.&A.E.E./767e — H.J.662/G, "Take-off trials"** (the
   prototype FB.Mk VI; the airframe was destroyed in a take-off accident at
   Boscombe Down on 30 Jul 1942, per aviation-safety.net wikibase 72081) —
   referenced on the cover report list of HJ679 but not digitised on
   wwiiaircraftperformance.org and not found elsewhere.
3. **A.P. 1565T** (Spitfire XIV/XIX Pilot's Notes) scan — reached via a
   DocDroid signed download URL that has expired; the PDF and its OCR are
   kept locally in the research sandbox, so the content above is real but
   carries no live citable URL.
4. **P-38 "Take-off, Climb and Landing Chart"** (Section III fold-out of the
   P-38H/J/L flying instructions) — referenced by §10 but not present in the
   theshermtank.com scan.
5. **TO 01-75FF-1** (25 Sep 1943, P-38H/J-5 & F-5B-1) — announced with
   file-hosting download links on the Aviation Archives blog
   (<https://aviationarchives.blogspot.com/2022/01>); the download links were
   not resolved or verified, so the manual was not examined. (The theshermtank
   scan above is the same manual family and was examined instead.)
6. **AN 01-75FF-1 / AN 01-75FF-2** — no freely reachable copy located.

## Caveats

- All scanned-PDF and image quotes are RapidOCR readings; the Mosquito card
  values (840 / 795 / 860 yds) and the Spitfire card value (590 yds) were
  additionally confirmed by bounding-box re-OCR so that each number is
  paired with the correct row. OCR artefacts such as "121bs" (= "12 lb)")
  are noted in the tables.
- wwiiaircraftperformance.org paths that 404 on the `.org` host were re-served
  from the `.com/org/` mirror; both hosts return 200 for the URLs listed.
- migflug.com and (for direct fetches) other reference sites block automated
  access (403); their quoted text came from search-engine snippets of the
  same pages and is marked secondary regardless.