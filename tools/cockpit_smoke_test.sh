#!/usr/bin/env bash
# Cockpit-view renderer smoke test.
#
# Reproduces the pre-existing `create_frustum_points` failure: a 6,000 km far
# plane against the 0.05 m cockpit near plane degenerates the light culler's
# float frustum and leaves the 3D view blank. The test runs one non-headless
# cockpit sortie, greps stderr for the engine error and requires a screenshot.
#
# Usage: [COCKPIT_SHOT=/path/to/shot.png] ./tools/cockpit_smoke_test.sh [aircraft]
#
# Needs a renderer. Uses xvfb-run when present, otherwise $DISPLAY; exits 0
# with a "skipped" message when neither is available (e.g. a minimal CI box).
# Windowed runs: take /tmp/iron-skies-gpu.lock around the invocation.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

# Isolated Godot user-data (build/tool-profiles/...): the run must not read or
# rewrite the developer's settings.cfg. The aircraft is passed explicitly
# below; everything else uses the built-in defaults, never saved settings.
source "$root/tools/lib/godot_profile.sh"
isolate_godot_profile cockpit_smoke_test

aircraft="${1:-spitfire-mk9}"
log="$(mktemp)"
shot="${COCKPIT_SHOT:-$(mktemp --suffix=.png)}"
cleanup() {
  rm -f "$log"
  if [ -z "${COCKPIT_SHOT:-}" ]; then
    rm -f "$shot"
  fi
}
trap cleanup EXIT

runner=()
if command -v xvfb-run >/dev/null 2>&1; then
  runner=(xvfb-run -a)
elif [ -n "${DISPLAY:-}" ]; then
  runner=()
else
  echo "cockpit smoke test skipped: no display and no xvfb-run"
  exit 0
fi

set +e
timeout 120 "${runner[@]}" godot --path game --resolution 1280x720 scenes/Main.tscn -- \
  --air-start --aircraft "$aircraft" --camera cockpit --lock-cockpit-look \
  --screenshot "$shot" --screenshot-delay 3 >"$log" 2>&1
status=$?
set -e

if [ "$status" -ne 0 ]; then
  echo "cockpit run failed (exit $status):" >&2
  tail -40 "$log" >&2
  exit 1
fi

if grep -q "create_frustum_points" "$log"; then
  echo "cockpit view hit the frustum/degenerate-depth error:" >&2
  grep -m 5 -B 2 "create_frustum_points" "$log" >&2
  exit 1
fi

if grep -Eq 'ObjectDisposedException|ExceptionUtils\.LogException|Unhandled exception' "$log"; then
  echo "cockpit view threw an unhandled C# exception:" >&2
  grep -m 5 -A 6 -E 'ObjectDisposedException|ExceptionUtils\.LogException|Unhandled exception' "$log" >&2
  exit 1
fi

hero=""
case "$aircraft" in
  spitfire-mk9) hero="Spitfire LF IX" ;;
  me163-b1a) hero="Me 163 B-1a Komet" ;;
  ho229-v3) hero="Horten Ho 229 V3" ;;
  wellington-bx) hero="Wellington B Mk X" ;;
  pe2) hero="Petlyakov Pe-2FT" ;;
  il4) hero="Ilyushin Il-4 (DB-3F)" ;;
  hurricane-mk2b) hero="Hurricane Mk IIb" ;;
  yak1) hero="Yakovlev Yak-1" ;;
  yak9) hero="Yakovlev Yak-9D" ;;
  il2m3) hero="Ilyushin Il-2M3" ;;
  spitfire-mk2a) hero="Spitfire Mk IIa" ;;
  spitfire-mk14) hero="Spitfire F Mk XIVe" ;;
  bf109-f2) hero="Bf 109 F-2" ;;
  bf109-g6) hero="Bf 109 G-6" ;;
  bf109-k4) hero="Bf 109 K-4" ;;
  fw190-a8) hero="Fw 190 A-8" ;;
  fw190-d9) hero="Fw 190 D-9" ;;
  p51d-25) hero="P-51D-25" ;;
  p47b) hero="P-47B" ;;
  p47d-25) hero="P-47D-25" ;;
  typhoon-1b) hero="Typhoon Mk Ib" ;;
  tempest-v) hero="Tempest V" ;;
  me262-a1a) hero="Me 262 A-1a" ;;
  p38j) hero="P-38J-25" ;;
  p39q) hero="P-39Q-15" ;;
  mosquito-fb6) hero="Mosquito FB VI" ;;
  bf110-g4) hero="Bf 110 G-4" ;;
  ar234-b2) hero="Ar 234 B-2" ;;
  a20g) hero="A-20G Havoc" ;;
  ju87d) hero="Ju 87 D-5 Stuka" ;;
  po2) hero="Polikarpov Po-2" ;;
  ju88-a4) hero="Ju 88 A-4" ;;
  b25j) hero="B-25J Mitchell" ;;
  b26b) hero="B-26B Marauder" ;;
  he111-h16) hero="He 111 H-16" ;;
  c47) hero="C-47A Skytrain" ;;
  b17g) hero="B-17G Flying Fortress" ;;
  b24j) hero="B-24J Liberator" ;;
  lancaster-b1) hero="Lancaster B.I" ;;
  halifax-b3) hero="Halifax B.III" ;;
  ju52-3m) hero="Ju 52/3m" ;;
  la5fn) hero="Lavochkin La-5FN" ;;
  la7) hero="Lavochkin La-7" ;;
  yak3) hero="Yakovlev Yak-3" ;;
  tu2) hero="Tupolev Tu-2S" ;;
  i16) hero="Polikarpov I-16 Type 24" ;;
  hs129) hero="Henschel Hs 129 B-2" ;;
  fokker-dr1) hero="Fokker Dr.I" ;;
  albatros-dva) hero="Albatros D.Va" ;;
  nieuport-17) hero="Nieuport 17 C.1" ;;
  sopwith-triplane) hero="Sopwith Triplane" ;;
  sopwith-camel) hero="Sopwith F.1 Camel" ;;
  a6m2) hero="Mitsubishi A6M2 Model 21 Zero" ;;
  ki43) hero="Nakajima Ki-43-II Hayabusa" ;;
  he177) hero="Heinkel He 177 A-5 Greif" ;;
  cr42) hero="Fiat CR.42 Falco" ;;
esac
if [ -n "$hero" ]; then
  if ! grep -Fq "[cockpit] $hero 3D panel active" "$log" \
     || grep -Eq 'Shader compilation failed|SHADER ERROR' "$log"; then
    echo "hero cockpit or its shaders did not load" >&2
    tail -40 "$log" >&2
    exit 1
  fi
fi

if [ ! -s "$shot" ] || ! grep -Fq "Screenshot written to $shot" "$log"; then
  echo "cockpit screenshot was not written" >&2
  tail -40 "$log" >&2
  exit 1
fi

if [ "$(stat -c %s "$shot")" -lt 50000 ]; then
  echo "cockpit screenshot is suspiciously small" >&2
  exit 1
fi

echo "cockpit render smoke test passed ($aircraft, no frustum errors)"
