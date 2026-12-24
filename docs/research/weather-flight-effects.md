# Weather effects on flight

**Date:** 2026-12-24 · **Used by:** `CloudFieldModel.LocalAir.cs`, `IcingModel.cs`, `RunwayCondition.cs`,
[spec 0087](../specs/0087-weather-effects-on-flight-and-combat.md)

Sources for vertical air, turbulence, icing and runway grip, and what the model gives. Values marked
*estimate* have no source; replace them when one turns up.

## Vertical air

| Source | Content |
| --- | --- |
| Allen 2006, NASA [20060004052](https://ntrs.nasa.gov/citations/20060004052), eq. 11 (after Lenschow) | Mean updraught of a thermal: `w*·(z/zi)^⅓·(1 − 1.1·z/zi)`; `w*` 2.56 m/s on average in the Nevada desert, mixed layer 1,401 m |
| Mallaun et al. 2019, [ACP 19, 9769](https://doi.org/10.5194/acp-19-9769-2019) (CC BY 4.0) | 191 flights through small cumulus: mean +0.5 m/s, quartiles −0.7 and +1.7, up to 5 m/s; sinking shell of −0.4 to −0.8 m/s within a fifth of the cloud's width |
| US Weather Bureau Technical Paper 7, 1948 (public domain), tables 2 and 5 | Thunderstorms measured with P-61 aircraft: mean updraught 17–25 ft/s, mean downdraught 17–22 ft/s, largest 80–99 ft/s; mean effective gust 7.5–7.9 ft/s |

| Model (unit test) | Result | Range from the source |
| --- | --- | --- |
| Small cumulus in cloud: mean / median / 75 % | 0.59 / 0.54 / 1.21 m/s | 0.5 / 0.4 / 1.7 |
| Shell of a small cumulus, mean | −0.48 m/s | −0.4 to −0.8 |
| Cumulus congestus: mean / largest | 1.8 / 7.3 m/s | – |
| Storm updraught: mean / largest | 5.2 / 15.6 m/s | 5.2–7.6 / 24–30 |
| Storm downdraught, mean | −4.3 m/s | −5.2 to −6.7 |

Storms are a little weaker than measured, on purpose: the 1948 flights looked for the strongest cells.
Estimates: speed of the gust front (12 m/s), wave strength (±3 m/s), size of a bubble in a cloud (700 m).

## Icing

| Source | Content |
| --- | --- |
| NASA Twin Otter flights, [19840005105](https://ntrs.nasa.gov/citations/19840005105) | Ice thickness, drag and lift in natural icing |
| NASA Glenn, [A Pilot's Guide to In-Flight Icing](https://aircrafticing.grc.nasa.gov/1_1_3_2.html) | Largest lift −25 to −30 %, critical angle up to −8°; clear ice near −5 °C, mixed near −10 °C, rime near −15 °C |
| 14 CFR part 25, appendix C | Design range of drops: about 20 µm and 0.35 g/m³ |
| Boeing AN 01-20EF-1, B-17 manual (public domain) | Rubber boots on the wings, fluid on the propellers |

| Flight | Measured ice / drag | Model |
| --- | --- | --- |
| 83-9, clear ice, 0.35 g/m³, −4.4 °C, 36 min | 1.61 in / +62 % | 1.74 in / +60 % |
| 83-10, clear ice, 0.31 g/m³, −4 °C, 26 min | 1.44 in / +45 % | 1.11 in / +39 % |
| 83-11, rime, 0.29 g/m³, −10.6 °C, 46 min | 2.91 in / +15 % | 2.75 in / +18 % |

The report does not name the speed; the model assumes 130 kt. In the game a Spitfire Mk IX in cloud at
−8 °C slows from 117 to 108 m/s in 10 minutes and its slowest speed rises from 42.5 to 49.6 m/s; a B-17G
with boots slows from 98.8 to 95.7 m/s in 30 minutes. Both recover in warm air.

A fast aircraft heats its skin (`SurfaceTemperatureC`), so at 117 m/s no ice grows above about −5 °C.
Estimates: thrust loss of an iced propeller, melting and sublimation rate, share of liquid water between
−5 and −30 °C. The weight of the ice is left out: it is 1 to 2 % of the aircraft.

## Runway

NASA TP-2917, [19900006586](https://ntrs.nasa.gov/citations/19900006586), deceleration of two airliners:

| Surface | Boeing 727 | Second aircraft | Share of dry in the model |
| --- | --- | --- | --- |
| Dry | 0.46–0.50 g | 0.40–0.50 g | 1.00 |
| Wet | – | 0.35–0.42 g | 0.82 |
| Loose snow | 0.30–0.35 g | 0.25–0.28 g | 0.68, rolling drag +0.04 |
| Ice | 0.10–0.12 g | 0.20–0.25 g | 0.23 |

An Me 262 rolling at 40 m/s with 60 % brake stops after 318 m dry, 376 m wet, 372 m in snow and 1,170 m on ice.
