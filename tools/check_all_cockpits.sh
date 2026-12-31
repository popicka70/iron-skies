#!/usr/bin/env bash
# Run the measured cockpit gate for every shipped detailed fighter interior.
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

aircraft=(
  il2m3 me163-b1a ho229-v3 wellington-bx pe2 il4 hurricane-mk2b yak1 yak9 spitfire-mk2a spitfire-mk9 spitfire-mk14 tempest-v bf109-f2 bf109-g6 bf109-k4
  fw190-a8 fw190-d9 p51d-25 p47b p47d-25 typhoon-1b me262-a1a p38j p39q mosquito-fb6
  bf110-g4 ar234-b2 a20g ju87d ju88-a4 b25j b26b he111-h16 c47
  b17g b24j lancaster-b1 halifax-b3 ju52-3m la5fn la7 yak3 i16 tu2 hs129 po2 a6m2 he177
)

mkdir -p build/cockpit_geometry
status=0
for id in "${aircraft[@]}"; do
  log="build/cockpit_geometry/${id}.log"
  echo "checking $id"
  if ! flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
      --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- \
      --aircraft "$id" >"$log" 2>&1; then
    status=1
  fi
  tail -n 10 "$log"
done

exit "$status"
