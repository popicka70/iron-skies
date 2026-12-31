"""Curated WW1 & WW2 historical livery compatibility rules for all 52 aircraft (Spec 0180 / ADR-0073).

Protected project-original data module (ADR-0015). All rights reserved.

Each aircraft entry specifies:
  - role: "fighter" | "heavy-fighter" | "bomber" | "ww1-fighter" | "flying-wing"
  - allowedMarkings: historically meaningful national markings in priority order
    (always includes the aircraft's defaultMarkings and "none")
  - excludedCamos: family camouflages marked historicalForAircraft=False for this
    specific variant (still available whenever the user turns historical filtering OFF)
  - camoMarkings: optional per-camouflage allowedMarkings override restricting theatre
    or Lend-Lease paint schemes to operators that historically wore them
"""

from __future__ import annotations

from typing import Any

HISTORICAL_RULES: dict[str, dict[str, Any]] = {
    # --- WW1 Central Powers (2) ---
    "fokker-dr1": {
        "role": "ww1-fighter",
        "allowedMarkings": ["ww1-german-1917", "none"],
        "excludedCamos": ["ww1-albatros-plywood-mauve", "ww1-jasta5-green-tail"],
    },
    "albatros-dva": {
        "role": "ww1-fighter",
        "allowedMarkings": ["ww1-german-1917", "none"],
        "excludedCamos": ["ww1-fokker-streaked-olive", "ww1-jasta10-voss-olive"],
    },
    # --- WW1 Entente (3) ---
    "nieuport-17": {
        "role": "ww1-fighter",
        "allowedMarkings": ["ww1-french-1916", "ww1-rfc-1917", "none"],
        "excludedCamos": [
            "ww1-rnas-black-flight", "ww1-camel-209sqn-brown",
            "ww1-camel-43sqn-white-tail", "ww1-camel-night-comic", "ww1-rnas-shipboard-grey",
        ],
        "camoMarkings": {
            "ww1-escadrille-cigognes": ["ww1-french-1916"],
            "ww1-lafayette-escadrille": ["ww1-french-1916"],
            "ww1-french-5color-camo": ["ww1-french-1916"],
            "ww1-rfc-pc10-linen": ["ww1-rfc-1917"],
            "ww1-rfc-pc12-red-brown": ["ww1-rfc-1917"],
        },
    },
    "sopwith-triplane": {
        "role": "ww1-fighter",
        "allowedMarkings": ["ww1-rfc-1917", "ww1-french-1916", "none"],
        "excludedCamos": [
            "ww1-nieuport-aluminum-dope", "ww1-escadrille-cigognes", "ww1-lafayette-escadrille",
            "ww1-camel-209sqn-brown", "ww1-camel-43sqn-white-tail", "ww1-camel-night-comic",
            "ww1-french-5color-camo",
        ],
        "camoMarkings": {
            "ww1-rnas-black-flight": ["ww1-rfc-1917"],
            "ww1-rnas-shipboard-grey": ["ww1-rfc-1917"],
            "ww1-rfc-pc12-red-brown": ["ww1-rfc-1917"],
        },
    },
    "sopwith-camel": {
        "role": "ww1-fighter",
        "allowedMarkings": ["ww1-rfc-1917", "none"],
        "excludedCamos": [
            "ww1-nieuport-aluminum-dope", "ww1-rnas-black-flight", "ww1-escadrille-cigognes",
            "ww1-lafayette-escadrille", "ww1-french-5color-camo",
        ],
    },
    # --- Bf 109 Family (3) ---
    "bf109-f2": {
        "role": "fighter",
        "allowedMarkings": [
            "luftwaffe-1941", "luftwaffe-1944", "slovak-svz-1941", "slovak-svz-1939",
            "hungarian-mkhl", "romanian-arr", "none",
        ],
        "excludedCamos": ["rlm-81-82-76-late", "rlm-81-83-76-forest", "night-rlm-22-75"],
        "camoMarkings": {
            "rlm-79-80-78-trop": ["luftwaffe-1941", "luftwaffe-1944"],
            "rlm-79-78-sand": ["luftwaffe-1941", "luftwaffe-1944"],
        },
    },
    "bf109-g6": {
        "role": "fighter",
        "allowedMarkings": [
            "luftwaffe-1944", "luftwaffe-1941", "slovak-snp-1944", "slovak-svz-1941",
            "czechoslovak-1945", "hungarian-mkhl", "romanian-arr", "finnish-1945", "swiss-1944", "none",
        ],
        "excludedCamos": ["rlm-02-71-65-bof"],
        "camoMarkings": {
            "rlm-79-80-78-trop": ["luftwaffe-1941", "luftwaffe-1944"],
            "rlm-79-78-sand": ["luftwaffe-1941", "luftwaffe-1944"],
            "night-rlm-22-75": ["luftwaffe-1944", "luftwaffe-1941"],
        },
    },
    "bf109-k4": {
        "role": "fighter",
        "allowedMarkings": ["luftwaffe-1944", "czechoslovak-1945", "none"],
        "excludedCamos": [
            "rlm-70-71-65-early", "rlm-02-71-65-bof",
            "rlm-79-80-78-trop", "rlm-79-78-sand", "night-rlm-22-75",
        ],
    },
    # --- RAF Fighters (7) ---
    "spitfire-mk2a": {
        "role": "fighter",
        "allowedMarkings": ["raf-1940", "raf-1944", "polish-1944", "czechoslovak-1945", "free-french-1944", "none"],
        "excludedCamos": [
            "raf-day-fighter-dday", "raf-day-fighter-dday-lower", "raf-seac-jungle",
            "raf-desert-mto", "raf-mediterranean-sicily", "raf-winter-whitewash", "raf-high-speed-silver",
        ],
    },
    "spitfire-mk9": {
        "role": "fighter",
        "allowedMarkings": [
            "raf-1944", "usaaf-1944", "vvs-1943", "czechoslovak-1945",
            "polish-1944", "free-french-1944", "italian-anr", "none",
        ],
        "excludedCamos": ["raf-bob-temperate"],
        "camoMarkings": {
            "raf-day-fighter-dday": ["raf-1944", "polish-1944", "czechoslovak-1945", "free-french-1944"],
            "raf-day-fighter-dday-lower": ["raf-1944", "polish-1944", "czechoslovak-1945", "free-french-1944"],
            "raf-desert-mto": ["raf-1944", "usaaf-1944", "polish-1944", "free-french-1944", "italian-anr"],
            "raf-mediterranean-sicily": ["raf-1944", "usaaf-1944", "polish-1944", "free-french-1944", "italian-anr"],
            "raf-winter-whitewash": ["vvs-1943", "raf-1944"],
            "raf-seac-jungle": ["raf-1944"],
        },
    },
    "spitfire-mk14": {
        "role": "fighter",
        "allowedMarkings": ["raf-1944", "polish-1944", "free-french-1944", "none"],
        "excludedCamos": ["raf-bob-temperate", "raf-desert-mto", "raf-mediterranean-sicily", "raf-winter-whitewash"],
    },
    "hurricane-mk2b": {
        "role": "fighter",
        "allowedMarkings": [
            "raf-1940", "raf-1944", "vvs-1941", "vvs-1943",
            "polish-1944", "czechoslovak-1945", "free-french-1944", "none",
        ],
        "excludedCamos": ["raf-day-fighter-dday", "raf-day-fighter-dday-lower", "raf-pru-blue", "raf-high-speed-silver"],
        "camoMarkings": {
            "raf-winter-whitewash": ["vvs-1941", "vvs-1943", "raf-1940", "raf-1944"],
            "raf-desert-mto": ["raf-1940", "raf-1944", "free-french-1944", "polish-1944"],
            "raf-mediterranean-sicily": ["raf-1940", "raf-1944", "free-french-1944", "polish-1944"],
            "raf-seac-jungle": ["raf-1940", "raf-1944"],
        },
    },
    "typhoon-1b": {
        "role": "fighter",
        "allowedMarkings": ["raf-1944", "none"],
        "excludedCamos": [
            "raf-bob-temperate", "raf-desert-mto", "raf-mediterranean-sicily",
            "raf-pru-blue", "raf-seac-jungle", "raf-winter-whitewash",
        ],
    },
    "tempest-v": {
        "role": "fighter",
        "allowedMarkings": ["raf-1944", "free-french-1944", "none"],
        "excludedCamos": [
            "raf-bob-temperate", "raf-desert-mto", "raf-mediterranean-sicily",
            "raf-pru-blue", "raf-seac-jungle", "raf-winter-whitewash",
        ],
    },
    "mosquito-fb6": {
        "role": "heavy-fighter",
        "allowedMarkings": ["raf-1944", "czechoslovak-1945", "polish-1944", "free-french-1944", "none"],
        "excludedCamos": ["raf-bob-temperate", "raf-desert-mto", "raf-winter-whitewash"],
    },
    # --- RAF Bombers (3) ---
    "lancaster-b1": {
        "role": "bomber",
        "allowedMarkings": ["raf-1944", "polish-1944", "none"],
        "excludedCamos": ["raf-temperate-early", "raf-desert-night", "raf-maritime-slate", "raf-winter-whitewash"],
    },
    "halifax-b3": {
        "role": "bomber",
        "allowedMarkings": ["raf-1944", "free-french-1944", "polish-1944", "none"],
        "excludedCamos": ["raf-temperate-early", "raf-tiger-force", "raf-winter-whitewash"],
    },
    "wellington-bx": {
        "role": "bomber",
        "allowedMarkings": ["raf-1944", "raf-1940", "czechoslovak-1945", "polish-1944", "free-french-1944", "none"],
        "excludedCamos": ["raf-tiger-force", "raf-winter-whitewash"],
    },
    # --- USAAF Fighters (5) ---
    "p51d-25": {
        "role": "fighter",
        "allowedMarkings": ["usaaf-1944", "raf-1944", "polish-1944", "free-french-1944", "swiss-1944", "none"],
        "excludedCamos": ["usaaf-mto-desert", "usaaf-vvs-lend-lease", "usaaf-od-medium-green"],
        "camoMarkings": {
            "usaaf-raf-day-fighter": ["raf-1944", "polish-1944", "free-french-1944"],
            "usaaf-nmf-red-tails": ["usaaf-1944"],
            "usaaf-nmf-yellow-nose": ["usaaf-1944"],
            "usaaf-nmf-blue-nose": ["usaaf-1944"],
            "usaaf-nmf-dday": ["usaaf-1944", "raf-1944", "polish-1944", "free-french-1944"],
            "usaaf-od-dday": ["usaaf-1944", "raf-1944", "polish-1944", "free-french-1944"],
        },
    },
    "p47d-25": {
        "role": "fighter",
        "allowedMarkings": ["usaaf-1944", "raf-1944", "vvs-1943", "free-french-1944", "none"],
        "excludedCamos": ["usaaf-nmf-red-tails", "usaaf-nmf-yellow-nose", "usaaf-nmf-blue-nose", "usaaf-mto-desert"],
        "camoMarkings": {
            "usaaf-raf-day-fighter": ["raf-1944", "free-french-1944"],
            "usaaf-vvs-lend-lease": ["vvs-1943"],
            "usaaf-nmf-dday": ["usaaf-1944", "raf-1944", "free-french-1944"],
            "usaaf-od-dday": ["usaaf-1944", "raf-1944", "free-french-1944"],
        },
    },
    "p47b": {
        "role": "fighter",
        "allowedMarkings": ["usaaf-1942", "usaaf-1944", "none"],
        "excludedCamos": [
            "usaaf-nmf-standard", "usaaf-nmf-dday", "usaaf-nmf-red-tails",
            "usaaf-nmf-yellow-nose", "usaaf-nmf-blue-nose", "usaaf-od-dday",
            "usaaf-mto-desert", "usaaf-raf-day-fighter", "usaaf-vvs-lend-lease", "usaaf-winter-whitewash",
        ],
    },
    "p38j": {
        "role": "heavy-fighter",
        "allowedMarkings": ["usaaf-1944", "usaaf-1942", "free-french-1944", "none"],
        "excludedCamos": [
            "usaaf-nmf-red-tails", "usaaf-nmf-yellow-nose", "usaaf-nmf-blue-nose",
            "usaaf-raf-day-fighter", "usaaf-vvs-lend-lease",
        ],
        "camoMarkings": {
            "usaaf-nmf-dday": ["usaaf-1944", "free-french-1944"],
            "usaaf-od-dday": ["usaaf-1944", "free-french-1944"],
        },
    },
    "p39q": {
        "role": "fighter",
        "allowedMarkings": ["usaaf-1944", "usaaf-1942", "vvs-1943", "vvs-1941", "free-french-1944", "italian-anr", "none"],
        "excludedCamos": [
            "usaaf-nmf-standard", "usaaf-nmf-dday", "usaaf-nmf-red-tails",
            "usaaf-nmf-yellow-nose", "usaaf-nmf-blue-nose", "usaaf-od-dday", "usaaf-raf-day-fighter",
        ],
        "camoMarkings": {
            "usaaf-vvs-lend-lease": ["vvs-1943", "vvs-1941"],
            "usaaf-winter-whitewash": ["vvs-1943", "vvs-1941"],
            "usaaf-mto-desert": ["usaaf-1942", "usaaf-1944", "free-french-1944", "italian-anr"],
        },
    },
    # --- USAAF Bombers & Transport (6) ---
    "b17g": {
        "role": "bomber",
        "allowedMarkings": ["usaaf-1944", "raf-1944", "none"],
        "excludedCamos": ["usaaf-nmf-dday", "usaaf-od-dday", "usaaf-vvs-lend-lease"],
        "camoMarkings": {
            "usaaf-nmf-red-tail-group": ["usaaf-1944"],
            "usaaf-nmf-yellow-tail-group": ["usaaf-1944"],
            "usaaf-pacific-sea-grey": ["raf-1944", "usaaf-1944"],
        },
    },
    "b24j": {
        "role": "bomber",
        "allowedMarkings": ["usaaf-1944", "raf-1944", "czechoslovak-1945", "polish-1944", "none"],
        "excludedCamos": ["usaaf-nmf-dday", "usaaf-od-dday", "usaaf-vvs-lend-lease"],
        "camoMarkings": {
            "usaaf-nmf-red-tail-group": ["usaaf-1944"],
            "usaaf-nmf-yellow-tail-group": ["usaaf-1944"],
        },
    },
    "b25j": {
        "role": "bomber",
        "allowedMarkings": ["usaaf-1944", "usaaf-1942", "raf-1944", "vvs-1943", "polish-1944", "free-french-1944", "none"],
        "excludedCamos": ["usaaf-night-carpetbagger"],
        "camoMarkings": {
            "usaaf-vvs-lend-lease": ["vvs-1943"],
            "usaaf-nmf-red-tail-group": ["usaaf-1944"],
            "usaaf-nmf-yellow-tail-group": ["usaaf-1944"],
            "usaaf-nmf-dday": ["usaaf-1944", "raf-1944", "polish-1944", "free-french-1944"],
            "usaaf-od-dday": ["usaaf-1944", "raf-1944", "polish-1944", "free-french-1944"],
        },
    },
    "b26b": {
        "role": "bomber",
        "allowedMarkings": ["usaaf-1944", "usaaf-1942", "raf-1944", "free-french-1944", "none"],
        "excludedCamos": ["usaaf-night-carpetbagger", "usaaf-pacific-sea-grey", "usaaf-vvs-lend-lease", "usaaf-winter-whitewash"],
    },
    "a20g": {
        "role": "bomber",
        "allowedMarkings": ["usaaf-1944", "usaaf-1942", "raf-1944", "vvs-1943", "free-french-1944", "none"],
        "excludedCamos": ["usaaf-nmf-red-tail-group", "usaaf-nmf-yellow-tail-group", "usaaf-night-carpetbagger", "usaaf-pacific-sea-grey"],
        "camoMarkings": {
            "usaaf-vvs-lend-lease": ["vvs-1943"],
            "usaaf-nmf-dday": ["usaaf-1944", "raf-1944", "free-french-1944"],
            "usaaf-od-dday": ["usaaf-1944", "raf-1944", "free-french-1944"],
        },
    },
    "c47": {
        "role": "bomber",
        "allowedMarkings": ["usaaf-1944", "usaaf-1942", "raf-1944", "vvs-1943", "free-french-1944", "czechoslovak-1945", "polish-1944", "none"],
        "excludedCamos": ["usaaf-nmf-red-tail-group", "usaaf-nmf-yellow-tail-group", "usaaf-night-carpetbagger", "usaaf-pacific-sea-grey"],
        "camoMarkings": {
            "usaaf-vvs-lend-lease": ["vvs-1943", "czechoslovak-1945", "polish-1944"],
            "usaaf-nmf-dday": ["usaaf-1944", "raf-1944", "free-french-1944"],
            "usaaf-od-dday": ["usaaf-1944", "raf-1944", "free-french-1944"],
        },
    },
    # --- Luftwaffe Remaining (12) ---
    "fw190-a8": {
        "role": "fighter",
        "allowedMarkings": ["luftwaffe-1944", "hungarian-mkhl", "free-french-1944", "none"],
        "excludedCamos": ["lw-rlm-02-71-65", "lw-trop-spotted", "lw-trop-sand", "lw-maritime-72-73", "lw-nachtjaeger-squiggle"],
    },
    "fw190-d9": {
        "role": "fighter",
        "allowedMarkings": ["luftwaffe-1944", "none"],
        "excludedCamos": [
            "lw-rlm-70-71-65", "lw-rlm-02-71-65", "lw-nachtjaeger-squiggle",
            "lw-night-rlm-22", "lw-trop-spotted", "lw-trop-sand", "lw-maritime-72-73",
        ],
    },
    "bf110-g4": {
        "role": "heavy-fighter",
        "allowedMarkings": ["luftwaffe-1944", "luftwaffe-1941", "hungarian-mkhl", "none"],
        "excludedCamos": ["lw-rlm-02-71-65", "lw-trop-spotted", "lw-trop-sand", "lw-maritime-72-73", "lw-bare-metal"],
    },
    "me262-a1a": {
        "role": "fighter",
        "allowedMarkings": ["luftwaffe-1944", "czechoslovak-1945", "none"],
        "excludedCamos": [
            "lw-rlm-70-71-65", "lw-rlm-02-71-65", "lw-trop-spotted",
            "lw-trop-sand", "lw-maritime-72-73", "lw-winter-whitewash", "lw-night-rlm-22",
        ],
    },
    "me163-b1a": {
        "role": "fighter",
        "allowedMarkings": ["luftwaffe-1944", "none"],
        "excludedCamos": [
            "lw-rlm-70-71-65", "lw-rlm-02-71-65", "lw-nachtjaeger-squiggle",
            "lw-night-rlm-22", "lw-trop-spotted", "lw-trop-sand", "lw-maritime-72-73", "lw-winter-whitewash",
        ],
    },
    "ho229-v3": {
        "role": "flying-wing",
        "allowedMarkings": ["luftwaffe-1944", "none"],
        "excludedCamos": [
            "lw-rlm-70-71-65", "lw-rlm-02-71-65", "lw-nachtjaeger-squiggle",
            "lw-night-rlm-22", "lw-trop-spotted", "lw-trop-sand", "lw-maritime-72-73", "lw-winter-whitewash",
        ],
    },
    "ju87d": {
        "role": "bomber",
        "allowedMarkings": ["luftwaffe-1941", "luftwaffe-1944", "hungarian-mkhl", "romanian-arr", "slovak-svz-1941", "none"],
        "excludedCamos": ["lw-rlm-02-71-65", "lw-nachtjaeger-squiggle", "lw-bare-metal"],
        "camoMarkings": {
            "lw-trop-spotted": ["luftwaffe-1941", "luftwaffe-1944"],
            "lw-trop-sand": ["luftwaffe-1941", "luftwaffe-1944"],
        },
    },
    "hs129": {
        "role": "heavy-fighter",
        "allowedMarkings": ["luftwaffe-1944", "luftwaffe-1941", "romanian-arr", "hungarian-mkhl", "none"],
        "excludedCamos": ["lw-rlm-02-71-65", "lw-nachtjaeger-squiggle", "lw-night-rlm-22", "lw-maritime-72-73", "lw-bare-metal"],
        "camoMarkings": {
            "lw-trop-spotted": ["luftwaffe-1941", "luftwaffe-1944"],
            "lw-trop-sand": ["luftwaffe-1941", "luftwaffe-1944"],
        },
    },
    "ju88-a4": {
        "role": "bomber",
        "allowedMarkings": ["luftwaffe-1941", "luftwaffe-1944", "finnish-1945", "hungarian-mkhl", "romanian-arr", "none"],
        "excludedCamos": ["lw-rlm-02-71-65", "lw-bare-metal"],
        "camoMarkings": {
            "lw-trop-spotted": ["luftwaffe-1941", "luftwaffe-1944"],
            "lw-trop-sand": ["luftwaffe-1941", "luftwaffe-1944"],
            "lw-maritime-72-73": ["luftwaffe-1941", "luftwaffe-1944"],
        },
    },
    "he111-h16": {
        "role": "bomber",
        "allowedMarkings": ["luftwaffe-1941", "luftwaffe-1944", "romanian-arr", "hungarian-mkhl", "slovak-svz-1941", "slovak-svz-1939", "none"],
        "excludedCamos": ["lw-rlm-02-71-65", "lw-nachtjaeger-squiggle", "lw-bare-metal"],
        "camoMarkings": {
            "lw-trop-spotted": ["luftwaffe-1941", "luftwaffe-1944"],
            "lw-trop-sand": ["luftwaffe-1941", "luftwaffe-1944"],
            "lw-maritime-72-73": ["luftwaffe-1941", "luftwaffe-1944"],
        },
    },
    "ar234-b2": {
        "role": "bomber",
        "allowedMarkings": ["luftwaffe-1944", "none"],
        "excludedCamos": [
            "lw-rlm-70-71-65", "lw-rlm-02-71-65", "lw-trop-spotted",
            "lw-trop-sand", "lw-maritime-72-73", "lw-winter-whitewash", "lw-bare-metal",
        ],
    },
    "ju52-3m": {
        "role": "bomber",
        "allowedMarkings": [
            "luftwaffe-1941", "luftwaffe-1944", "slovak-svz-1941", "slovak-svz-1939",
            "hungarian-mkhl", "romanian-arr", "swiss-1944", "free-french-1944", "none",
        ],
        "excludedCamos": ["lw-nachtjaeger-squiggle", "lw-rlm-81-82-76", "lw-rlm-81-83-76"],
        "camoMarkings": {
            "lw-trop-spotted": ["luftwaffe-1941", "luftwaffe-1944"],
            "lw-trop-sand": ["luftwaffe-1941", "luftwaffe-1944"],
        },
    },
    # --- Soviet VVS (11) ---
    "yak1": {
        "role": "fighter",
        "allowedMarkings": ["vvs-1941", "vvs-1943", "polish-1944", "free-french-1944", "none"],
        "excludedCamos": ["vvs-night-witch", "vvs-czechoslovak-carpathian"],
    },
    "yak3": {
        "role": "fighter",
        "allowedMarkings": ["vvs-1943", "free-french-1944", "none"],
        "excludedCamos": ["vvs-a24m-solid-green", "vvs-night-witch", "vvs-steppe-summer", "vvs-czechoslovak-carpathian"],
    },
    "yak9": {
        "role": "fighter",
        "allowedMarkings": ["vvs-1943", "polish-1944", "free-french-1944", "none"],
        "excludedCamos": ["vvs-a24m-solid-green", "vvs-night-witch"],
    },
    "la5fn": {
        "role": "fighter",
        "allowedMarkings": ["vvs-1943", "czechoslovak-1945", "slovak-snp-1944", "none"],
        "excludedCamos": ["vvs-a24m-solid-green", "vvs-night-witch"],
        "camoMarkings": {
            "vvs-czechoslovak-carpathian": ["czechoslovak-1945", "slovak-snp-1944", "vvs-1943"],
        },
    },
    "la7": {
        "role": "fighter",
        "allowedMarkings": ["vvs-1943", "czechoslovak-1945", "none"],
        "excludedCamos": ["vvs-a24m-solid-green", "vvs-night-witch", "vvs-steppe-summer"],
        "camoMarkings": {
            "vvs-czechoslovak-carpathian": ["czechoslovak-1945", "vvs-1943"],
        },
    },
    "i16": {
        "role": "fighter",
        "allowedMarkings": ["vvs-1941", "vvs-1943", "none"],
        "excludedCamos": [
            "vvs-amt11-12-grey", "vvs-nkap-3tone", "vvs-night-witch",
            "vvs-czechoslovak-carpathian", "vvs-postwar-silver",
        ],
    },
    "il2m3": {
        "role": "bomber",
        "allowedMarkings": ["vvs-1943", "vvs-1941", "czechoslovak-1945", "polish-1944", "none"],
        "excludedCamos": ["vvs-amt11-12-grey", "vvs-night-witch", "vvs-postwar-silver"],
    },
    "pe2": {
        "role": "bomber",
        "allowedMarkings": ["vvs-1943", "vvs-1941", "czechoslovak-1945", "polish-1944", "finnish-1945", "none"],
        "excludedCamos": ["vvs-night-witch", "vvs-postwar-silver"],
    },
    "tu2": {
        "role": "bomber",
        "allowedMarkings": ["vvs-1943", "polish-1944", "none"],
        "excludedCamos": ["vvs-a24m-solid-green", "vvs-night-witch", "vvs-steppe-summer", "vvs-czechoslovak-carpathian"],
    },
    "il4": {
        "role": "bomber",
        "allowedMarkings": ["vvs-1943", "vvs-1941", "finnish-1945", "none"],
        "excludedCamos": ["vvs-amt11-12-grey", "vvs-czechoslovak-carpathian", "vvs-postwar-silver"],
    },
    "po2": {
        "role": "bomber",
        "allowedMarkings": ["vvs-1943", "vvs-1941", "polish-1944", "czechoslovak-1945", "slovak-snp-1944", "none"],
        "excludedCamos": ["vvs-amt11-12-grey", "vvs-naval-grey", "vvs-postwar-silver"],
    },
}


def apply_historical_metadata(aid: str, camos: list[dict[str, Any]]) -> tuple[str, list[str], list[dict[str, Any]]]:
    """Return (aircraftRole, allowedMarkings, annotated_camos) for aircraft `aid`."""
    rule = HISTORICAL_RULES[aid]
    role = str(rule["role"])
    allowed_markings = list(rule["allowedMarkings"])
    excluded = set(rule.get("excludedCamos", []))
    camo_markings: dict[str, list[str]] = rule.get("camoMarkings", {})

    annotated: list[dict[str, Any]] = []
    for raw in camos:
        entry = dict(raw)
        cid = entry["id"]
        if cid in excluded:
            entry["historicalForAircraft"] = False
        else:
            entry.pop("historicalForAircraft", None)
        if cid in camo_markings:
            entry["allowedMarkings"] = list(camo_markings[cid])
        else:
            entry.pop("allowedMarkings", None)
        annotated.append(entry)
    return role, allowed_markings, annotated
