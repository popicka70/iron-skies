# Halifax B.III flight-model validation

The exterior is an extended-wing B.III with representative 1944 markings for
LV907, NP-F, No. 158 Squadron at RAF Lissett. Performance comparisons are for
the type at the source's weights, not a reconstruction of LV907's loading.

## References and model assumptions

- [Air Ministry Halifax III Aircraft Data Sheet, card 6, 15 January 1945](https://www.wwiiaircraftperformance.org/Halifax/Halifax_III_ADS.jpg):
  37,870 lb tare, 54,400 lb mean, 65,000 lb maximum, 1,275 ft² gross wing,
  1,986 Imperial gal standard long-range capacity and four Hercules XVI.
  Published maximum shaft powers: 1,675 bhp at 4,500 ft in M gear and
  1,455 bhp at 12,000 ft in S gear. The game interpolates between the two
  supercharger ranges and uses density fall-off above their ratings.
  [Aviation Gazetteer](https://airmuseums.co.uk/hangar/handley-page-halifax)
  supplies 1,615 hp per engine for take-off and overall dimensions of
  31.75 m span, 21.82 m length and 6.32 m three-point height.
- [AP 1480A recognition sheet](../../../../docs/art/reference/halifax-b3/halifax-b3-ap1480a.png):
  engine stations, outer mold lines and main/tailwheel arrangement.
  The drawing gives no loading datum. Numerically integrating the loft plan
  gives 3.995 m MAC with its leading edge at s = 7.256 m; the datum is
  assumed at s = 8.20 m (23.6% MAC). The 3.95 m FDM chord is a rounded
  engineering estimate. Each propeller centre is located in that frame.
  Main contacts are 0.80 m ahead of the datum, at ±3.78 m; the tail contact
  is 11.66 m behind. Gear geometry is inferred, not a factory measurement.
- [USAAF Eng-47-1658-G, 8 December 1943, pp. 1–2](https://www.wwiiaircraftperformance.org/Halifax/Halifax_Eng-47-1658-G.pdf):
  Halifax II and III flown at approximately 53,000 lb and normal CG;
  handling and stall figures reported jointly. Clean power-off stall was
  100 mph IAS; 80 mph IAS with gear and flaps down.
- [Halifax flight engineer's notes](https://ibccdigitalarchive.lincoln.ac.uk/collections/document/33722):
  155 mph IAS in initial climb, then 145 mph above 16,000 ft. The reference
  card gives climb time but not its detailed power, cooling or IAS schedule.

The clean lift curve and drag polar are estimates calibrated to these anchors,
not factory polar data. Fuel conversion uses 0.72 kg/L; mass inertias,
propulsive efficiency, 3.96 m visual prop diameter, cooling drag, control
derivatives and ground-contact tuning are estimates. The climb solver uses
best available rated power and cowl gills open (`cdRadiator = 0.023`);
the aggregate 20,000-ft result does not validate intermediate climb rates.

## Measured comparisons

`dotnet test tests/IronSkies.FlightModel.Tests --filter FullyQualifiedName~HalifaxB3 --logger 'console;verbosity=detailed'`
uses the game aero table and per-engine gearbox. Level and climb values
are steady/excess-power estimates, not instrument readings in a flight
test. Stall uses IAS ≈ sea-level EAS; no position-error curve was available.

| Metric and condition | Model | Published | Gate |
|---|---:|---:|---|
| Clean level TAS, 6,000 ft, 54,400 lb | 447.1 km/h | 278 mph (447.4 km/h), RAF card 6, M gear | −0.08%; ±3% |
| Clean level TAS, 13,500 ft, 54,400 lb | 453.6 km/h | 282 mph (453.8 km/h), RAF card 6, S gear | −0.05%; ±3% |
| Climb to 20,000 ft, 65,000 lb | 49.38 min | 50 min, RAF card 6 | −1.24%; ±5% |
| Clean power-off stall, 53,000 lb | 160.9 km/h | 100 mph IAS (160.9 km/h), joint USAAF II/III trial | <0.1%; ±5% |

With the port outboard prop feathered, a twenty-second 240 Hz scripted run
from 1,500 m, 80 m/s and 54,400 lb lost at most 6.9 m with 1.1° heading
error, 0.9° bank and 86.3 m/s final speed. Feathering both port engines
gave 7.1 m, 1.9°, 0.8° and 78.9 m/s. These are transient game checks, not
claims about minimum control speed, ceiling or engine-out take-off.

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft halifax-b3 --theatre normandy-1944 --start-location airfield`:
at 23,678 kg starting mass, initial ground hops settled before the sustained
lift-off flag at **309 m / 44.3 m/s**. The take-off gate completed at
**652 m / 20 s / 56.1 m/s**, bank ≤1.54°, heading error ≤0.90°,
tick 4848, hash `67444952666A9255`. Maximum-weight data card distance
is 1,000 yd over 50 ft; the in-game flight is lighter and not a matched
distance validation. No shared take-off logic was changed.
