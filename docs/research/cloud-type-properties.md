# Cloud type properties

**Date:** 2026-12-23 · **Used by:** [`cloud-types.json`](../../game/assets/weather/catalog/cloud-types.json),
[spec 0082](../specs/0082-weather-data-and-shared-cloud-field.md) step 5

The JSON file is the authority; each value there names its source. This note explains the choices.

## What is sourced and what is not

98 of 198 values have a source, 100 are estimates. A sourced range means that the range is
sourced; the typical value inside it is our choice unless the note in the file says otherwise.

| Field | Values with a source |
| --- | --- |
| `baseM` | 15 of 18 |
| `thicknessM` | 10 of 18 |
| `cellSizeKm` | 7 of 18 |
| `waterContentGm3` | 16 of 18 |
| `effectiveRadiusUm` | 16 of 18 |
| `verticalProfile` | 3 of 18 |
| `baseVariationM` | 0 of 18 |
| `topVariationM` | 0 of 18 |
| `rainRateMmH` | 8 of 18 |
| `updraughtMs` | 10 of 18 |
| `turbulence` | 13 of 18 |

Weakest points: how far base and top vary, and the vertical profile, are almost all estimates. For
clouds of the middle and high levels, little was found on vertical air motion. Correct them when a
better source turns up; the format needs no change.

## Extinction

Extinction is not stored. For drops much larger than the wavelength of light it follows from the water
content `L` and the effective radius `r`: `extinction = 3·L / (2·ρ·r)`, with ρ of water or ice. Checks:

- Fog: 8.1 per km gives a visibility of 480 m. Fog is defined by less than 1 km.
- Stratocumulus of typical thickness: optical depth 10. Wood 2012 gives below 1 to above 20.
- Cirrus: optical depth 0.5, so the sun shines through.
- Altostratus: the lecture table (0.2–0.5 g/m³) would hide the sun completely, but the FAA text says it
  can be dimly visible. The value 0.05 is an estimate that gives an optical depth of 3.6.

## Turbulence scale

The FAA text uses words. They are converted to the 0–1 scale of the simulator like this (our choice):

| Wording | Value |
| --- | --- |
| no turbulence | 0 |
| little or no turbulence | 0.05 |
| very little turbulence | 0.1 |
| some turbulence | 0.25 |
| very strong turbulence | 0.7 |
| violent turbulence | 1 |

Lenticular clouds are an exception. The FAA text warns of very strong turbulence near them; the value
0.3 assumes that it belongs to the air below the wave, not to the smooth cloud itself.

## Values

Ranges are minimum–typical–maximum. `*` marks an estimate. Base is above the ground.

| Type | Base m | Thickness m | Cell km | Water g/m³ | Radius µm | Extinction 1/km | Updraught m/s | Turbulence | Rain mm/h |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `fog` | 0–0–50* | 30–150–300 | 5–15–40* | 0.058 | 10.7 | 8.13 | 0–0–0.1* | 0* | 0–0–0.1* |
| `stratus` | 50–300–2000 | 150–400–900* | 5–15–40* | 0.28 | 7.33 | 57.3 | 0–0.2–0.5* | 0.05 | 0–0–0.2* |
| `stratus-fractus` | 50–250–600* | 50–150–300* | 0.3–0.8–2* | 0.1 | 7.33 | 20.5 | 0–0.5–1.5* | 0.3* | 0–0–0* |
| `stratocumulus` | 500–1000–2000 | 200–420–500 | 3–15–40 | 0.3 | 11.3 | 39.8 | 0.25–0.7–1.25 | 0.25 | 0–0.02–0.1 |
| `stratocumulus-rolls` | 500–1000–2000 | 200–420–500 | 2–5–12 | 0.3 | 11.3 | 39.8 | 0.25–0.9–1.25 | 0.3* | 0–0.02–0.1 |
| `cumulus-humilis` | 500–1200–3000 | 100–400–1000* | 0.3–1–2* | 0.26 | 5.77 | 67.6 | 0.2–2–5.5 | 0.25 | 0–0–0 |
| `cumulus-streets` | 500–1200–3000 | 200–600–1200* | 2–5–12 | 0.26 | 5.77 | 67.6 | 0.2–2–5.5 | 0.25 | 0–0–0 |
| `cumulus-mediocris` | 500–1100–3000 | 700–1300–2500* | 0.8–1.5–3 | 0.35 | 5.77 | 91 | 0.2–3–8 | 0.4* | 0–0–0.5* |
| `cumulus-congestus` | 300–900–3000* | 2000–3500–5500 | 2–4–8* | 1 | 12.68 | 118 | 2–6–25 | 0.7 | 0–2.5–10 |
| `cumulonimbus` | 200–800–4000 | 5000–7500–11500 | 5–12–24* | 1.5 | 12.68 | 177 | 5–15–45 | 1 | 2.5–15–50 |
| `cumulonimbus-incus` | 200–800–4000 | 7000–9500–11500 | 8–18–40* | 1.5 | 12.68 | 177 | 5–20–45 | 1 | 5–20–50 |
| `nimbostratus` | 500–1000–4000 | 2000–3500–5000 | 10–25–40* | 0.35 | 11.3 | 46.5 | 0–0.2–0.5* | 0.1 | 0.5–2–7.6 |
| `altostratus` | 2000–3500–7000 | 1000–2000–5000 | 10–25–40* | 0.05* | 30* | 2.5 | 0–0.1–0.3* | 0.05 | 0–0–0.5* |
| `altocumulus` | 2000–3500–7000 | 100–300–1000 | 0.035–0.2–0.6 | 0.14 | 12 | 17.5 | 0–0.5–1 | 0.25 | 0–0–0* |
| `altocumulus-lenticularis` | 2000–4500–7000 | 200–600–1500* | 5–10–35 | 0.14 | 12 | 17.5 | 1–3–8* | 0.3* | 0–0–0* |
| `cirrus` | 5000–8500–13000 | 100–1500–8000 | 1–5–20* | 0.026 | 91.7 | 0.464 | 0–0.1–1 | 0.05 | 0–0–0* |
| `cirrocumulus` | 5000–7500–13000 | 100–200–400* | 0.03–0.1–0.2 | 0.02* | 8* | 3.75 | 0–0.3–1* | 0.25 | 0–0–0* |
| `cirrostratus` | 5000–8000–13000 | 300–1500–4000* | 10–30–40* | 0.026 | 91.7 | 0.464 | 0–0.05–0.3* | 0 | 0–0–0* |

## Consequences for the cloud field

- Altocumulus and cirrocumulus elements (35–600 m and 30–200 m) are smaller than the 250 m map and the
  500 m lower limit of the pattern. The field must describe their patches; the elements belong to the
  drawn detail (spec 0082 step 7, spec 0083).
- Old presets never become streets, rolls, scud or lenticular clouds: the old format holds nothing that
  tells them apart. The scenarios of spec 0085 have to name them.

## Sources

Only facts were taken, no text or pictures.

| Id | Source |
| --- | --- |
| `wmo-levels` | [WMO International Cloud Atlas, Table 6, temperate region: low 0-2 km, middle 2-7 km, high 5-13 km](https://cloudatlas.wmo.int/en/some-useful-concepts-levels.html) |
| `wmo-genera` | [WMO International Cloud Atlas: apparent width of elements under 1 deg (Cc), 1-5 deg (Ac), over 5 deg (Sc); converted to metres at the height of the cloud](https://cloudatlas.wmo.int/en/altocumulus-ac.html) |
| `opac` | [Hess, Koepke and Schult 1998 (OPAC), Tables 1a and 1b as listed by GEISA: water or ice content and effective radius](https://geisa.aeris-data.fr/opac/) |
| `wood-2012` | [Wood 2012, Stratocumulus Clouds, Mon. Wea. Rev. 140: thickness, cell size, convective velocity, drizzle classes](https://atmos.washington.edu/~robwood/papers/reviews/sc_review_revised_single.pdf) |
| `yang-2016` | [Yang et al. 2016, Atmos. Chem. Phys. 16, 10159: aircraft measurements of draughts in isolated convective clouds](https://acp.copernicus.org/articles/16/10159/2016/acp-16-10159-2016.pdf) |
| `barrett-2020` | [Barrett et al. 2020, Atmos. Chem. Phys. 20, 1921, altocumulus: own measurements and literature review: thickness, water content, vertical velocity](https://doi.org/10.5194/acp-20-1921-2020) |
| `barahona-2017` | [Barahona et al. 2017, Direct estimation of the global distribution of vertical velocity within cirrus clouds, Sci. Rep. 2017: about 90 % of simulated standard deviations below 0.1 m/s](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5533806/) |
| `eumetrain` | [EUMeTrain, Lee Waves: wavelength 5-35 km, average about 10 km](https://resources.eumetrain.org/data/4/452/print_4.htm) |
| `faa-ac-00-6a` | [FAA AC 00-6A Aviation Weather, chapter 7: turbulence wording per cloud type, converted with the scale in docs/research/cloud-type-properties.md](https://aviationweather.ws/037_Identification.php) |
| `lecture-lwc` | [Mustansiriyah University, Cloud types and Properties: table of liquid water content per cloud type](https://uomustansiriyah.edu.iq/media/lectures/6/6_2020_02_11!08_04_41_PM.pdf) |
| `wiki-lwc` | [Wikipedia, Liquid water content (after Thompson 2007)](https://en.wikipedia.org/wiki/Liquid_water_content) |
| `wiki-fog` | [Wikipedia, Fog: radiation fog several hundred feet deep](https://en.wikipedia.org/wiki/Fog) |
| `wiki-stratocumulus` | [Wikipedia, Stratocumulus cloud: 500-2,000 m](https://en.wikipedia.org/wiki/Stratocumulus_cloud) |
| `wiki-cu-humilis` | [Wikipedia, Cumulus humilis cloud: forms at 500-3,000 m](https://en.wikipedia.org/wiki/Cumulus_humilis_cloud) |
| `wiki-cu-mediocris` | [Wikipedia, Cumulus mediocris cloud: 500-3,000 m, about as tall as wide](https://en.wikipedia.org/wiki/Cumulus_mediocris_cloud) |
| `wiki-cu-congestus` | [Wikipedia, Cumulus congestus cloud: tops about 6 km](https://en.wikipedia.org/wiki/Cumulus_congestus_cloud) |
| `wiki-cumulonimbus` | [Wikipedia, Cumulonimbus cloud: forms at 200-4,000 m, normal tops up to 12,000 m](https://en.wikipedia.org/wiki/Cumulonimbus_cloud) |
| `wiki-nimbostratus` | [Wikipedia, Nimbostratus cloud: 500-5,500 m](https://en.wikipedia.org/wiki/Nimbostratus_cloud) |
| `wiki-altostratus` | [Wikipedia, Altostratus cloud: 1,000-5,000 m thick](https://en.wikipedia.org/wiki/Altostratus_cloud) |
| `wiki-cirrus` | [Wikipedia, Cirrus cloud: 100-8,000 m thick, 1,500 m on average](https://en.wikipedia.org/wiki/Cirrus_cloud) |
| `wiki-rolls` | [Wikipedia, Horizontal convective rolls: wavelength 2 to 6 times (up to 10 times) the depth of a 1-2 km boundary layer](https://en.wikipedia.org/wiki/Horizontal_convective_rolls) |
| `wiki-cb-aviation` | [Wikipedia, Cumulonimbus and aviation: updraught speeds](https://en.wikipedia.org/wiki/Cumulonimbus_and_aviation) |
| `wiki-rain` | [Wikipedia, Rain: light below 2.5 mm/h, moderate 2.5-7.6 mm/h, heavy above that up to 50 mm/h](https://en.wikipedia.org/wiki/Rain) |

Rain and snow (spec 0086): extinction after ITU-R P.1814 (rain 1.076 R^0.67 dB/km, wet snow 3.79 R^0.72, dry snow
5.50 R^1.38). Evaporation below the cloud (0.2 mm/h per km), the 300 m melting layer, 0.25 flashes per minute and
mm/h, 25 % ground flashes and the snow line 800 m below the freezing level are estimates.
Also estimates: drying of the ground in 25 minutes, of a parked canopy in 2 minutes and in flight in 5 s; hail
from 8 mm/h (full at 13) in the core of a storm, melted after 3 to 4.5 km of warm air; fall speeds of 7.5 m/s for
rain, 1.2 to 4 for snow and sleet, 16 for hail; albedo of snowy country 0.6; length and strength of the sun
pillar; ice haze from -4 °C at the ground.

Not readable during the search: Atkinson and Zhang 1996 (cell sizes; Wood 2012 cites them) and the
SKYbrary pages. The FAA text was read in a copy of the public-domain guide because the FAA address
did not return the document.
