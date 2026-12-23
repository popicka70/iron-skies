#!/usr/bin/env bash
# gpu_attribution.sh — spec 0038 (L3): which feature costs how much main-viewport GPU time.
#
# Usage:
#   tools/gpu_attribution.sh ablate  <out-dir> [--quality ultra|high]... [--scenario clear|storm]...
#                                    [--only <variant>...] [--seconds N] [--res WxH]
#   tools/gpu_attribution.sh profile <out-dir> [--quality ...]... [--scenario ...]... [--only <variant>...]
#   tools/gpu_attribution.sh sweep   <out-dir> [--quality ...]... [--scenario ...]... [--only <variant>...] [--chunk N]
#                                    [--shots <dir>]
#   tools/gpu_attribution.sh frames  <out-dir> [--quality ...]... [--scenario ...]... [--only <variant>...] [--count N]
#   tools/gpu_attribution.sh report  <out-dir>
#   tools/gpu_attribution.sh --list                     # variant names and their game flags
#                                   (--only base-r2 repeats a variant; its files are tagged -r2)
#
# ablate   one tools/pacing_bench.sh run per (scenario, quality, variant): Spitfire cockpit looking
#          sideways over London (spit-side-london-clear / -storm), 3840x2160 window (renders about
#          3608x2030), VSync off. The number that matters is the p50 of the trace's gpu_ms column
#          (RenderingServer.viewport_get_measured_render_time_gpu of the main viewport, the same
#          column as the spec 0038 P0 table); --seconds 12 (default) is enough for a GPU p50.
# sweep    like ablate, but every variant of a chunk (default 14) is applied in turn inside ONE game
#          process (--gpu-sweep: 3 s settle + 4 s measurement per variant, [gpu-sweep] lines in the log),
#          so one lock hold of about two minutes replaces fourteen 45-second runs. Variants that need
#          a restart (cockpit mirror, glass hide, ...) are skipped; use ablate for them. --shots <dir>
#          also saves each step's view as <dir>/<scenario>.<quality>/c<chunk>/<variant>/f0001.png: the
#          flight is paused, so the frames of one chunk (one process) are the same camera pose and
#          `gpu_attribution_report.py compare/sheet` give the PSNR and the crop sheets. Frames from
#          different chunks are different poses (the pause lands on a different tick): compare within a chunk.
# profile  the same scenario with Godot's --gpu-profile (per-pass GPU times, averaged over the stable
#          window after the spawn hand-off); default variant: base.
# frames   fixed-timestep (--fixed-fps 60) lossless frame dumps of the same path per variant under
#          <out-dir>/frames/<scenario>.<quality>.<variant>/ (frames 601..600+N, default N=6); compare
#          two variants with `tools/gpu_attribution_report.py compare <dir-a> <dir-b>` (PSNR) and make
#          a crop sheet with `... sheet`. Dumps are ~10 MB per frame: delete them when done.
# report   python3 tools/gpu_attribution_report.py over <out-dir>.
#
# Every run uses an isolated Godot profile (XDG_DATA_HOME) and the shared GPU lock (inside
# pacing_bench.sh). Set XDG_DATA_HOME yourself to choose the profile directory.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BENCH="$ROOT/tools/pacing_bench.sh"

# name -> game flags. "base" is the preset untouched.
variant_flags() {
  case "$1" in
    base) echo "" ;;
    # anti-aliasing
    aa-msaa2) echo "--aa-mode msaa2" ;;
    aa-fxaa) echo "--aa-mode fxaa" ;;
    aa-smaa) echo "--aa-mode smaa" ;;
    aa-none) echo "--aa-mode none" ;;
    # screen-space effects
    no-ssao) echo "--no-ssao" ;;
    ssao-half) echo "--ssao-half" ;;
    ssao-full) echo "--ssao-full" ;;
    cloud-checker-1) echo "--cloud-checker 1" ;;
    before-l3) echo "--ssao-full --cloud-checker 1" ;;   # Ultra as it was before spec 0038 L3
    ssao-q2) echo "--ssao-quality 2" ;;
    no-ssil) echo "--no-ssil" ;;
    no-ssao-ssil) echo "--no-ssao --no-ssil" ;;
    no-glow) echo "--no-glow" ;;
    # volumetric fog
    no-volfog) echo "--no-volfog" ;;
    volfog-64) echo "--volfog-size 64" ;;
    volfog-no-temporal) echo "--no-volfog-temporal" ;;
    # volumetric clouds
    no-clouds) echo "--no-clouds" ;;
    cloud-steps-48) echo "--cloud-steps 48" ;;
    cloud-light-4) echo "--cloud-light-steps 4" ;;
    cloud-checker-2) echo "--cloud-checker 2" ;;
    cloud-scale-025) echo "--cloud-scale 0.25" ;;
    cloud-high) echo "--cloud-steps 48 --cloud-checker 2 --cloud-max-extent 960" ;;
    # shadows
    no-shadows) echo "--no-shadows" ;;
    shadow-filter-medium) echo "--shadow-filter medium" ;;
    shadow-filter-low) echo "--shadow-filter low" ;;
    shadow-atlas-2048) echo "--shadow-atlas 2048" ;;
    shadow-atlas-8192) echo "--shadow-atlas 8192" ;;
    shadow-dist-3500) echo "--shadow-distance 3500" ;;
    shadow-no-blend) echo "--no-shadow-blend" ;;
    shadow-high) echo "--shadow-filter medium --shadow-distance 3500 --no-shadow-blend" ;;
    # world content
    no-structures) echo "--no-structures" ;;
    no-forests) echo "--no-forests" ;;
    no-forest-shadows) echo "--no-forest-shadows" ;;
    no-canopy) echo "--no-canopy" ;;
    no-roadside-trees) echo "--no-roadside-trees" ;;
    no-ground-detail) echo "--no-ground-detail" ;;
    no-rock-shader) echo "--no-rock-shader" ;;
    no-airfield-props) echo "--no-airfield-props" ;;
    no-precip) echo "--no-precipitation" ;;
    # buildings near the camera (spec 0078)
    no-draw-order) echo "--no-draw-order" ;;
    no-near-detail) echo "--no-near-detail" ;;
    hide-roof-furniture) echo "--hide-nodes =NearChimneys,=NearDormers,=NearPartyWalls,=NearRoofMonitors" ;;
    # cockpit
    no-glass-refraction) echo "--no-glass-refraction" ;;
    no-mirror) echo "--no-cockpit-mirror" ;;
    no-cockpit-life) echo "--no-cockpit-life" ;;
    hide-glass) echo "--hide-material Glass" ;;   # coarse: also hides airfield and fuselage meshes that carry a glass surface
    hide-cockpit-glass) echo "--hide-nodes spitfire-mk9_lod0/Canopy,CanopyHoodGlass,ReflectorPane,ArmourPane,HoodPane,QuarterPanes,GaugeGlazing" ;;
    hide-cockpit) echo "--hide-nodes CockpitInteriorHero" ;;
    # candidate 4K rules for Ultra (spec 0038 L3): combinations of the switches above
    rule-ao-off) echo "--no-ssao --no-ssil" ;;
    rule-ao-off-msaa2) echo "--no-ssao --no-ssil --aa-mode msaa2" ;;
    rule-fxaa) echo "--aa-mode fxaa" ;;
    rule-fxaa-no-ssil) echo "--aa-mode fxaa --no-ssil" ;;
    rule-fxaa-ssao-half) echo "--aa-mode fxaa --no-ssil --ssao-half" ;;
    rule-smaa-no-ssil) echo "--aa-mode smaa --no-ssil" ;;
    rule-msaa2-no-ssil) echo "--aa-mode msaa2 --no-ssil --ssao-half" ;;
    rule-ao-off-shadow) echo "--no-ssao --no-ssil --shadow-filter medium --shadow-distance 3500 --no-shadow-blend --volfog-size 64" ;;
    rule-ao-off-cloud) echo "--no-ssao --no-ssil --cloud-steps 48 --cloud-checker 2 --cloud-max-extent 960" ;;
    rule-ao-off-all) echo "--no-ssao --no-ssil --shadow-filter medium --shadow-distance 3500 --no-shadow-blend --volfog-size 64 --cloud-steps 48 --cloud-checker 2 --cloud-max-extent 960" ;;
    rule-msaa2-all) echo "--aa-mode msaa2 --no-ssil --ssao-half --shadow-filter medium --shadow-distance 3500 --no-shadow-blend --volfog-size 64 --cloud-steps 48 --cloud-checker 2 --cloud-max-extent 960" ;;
    rule-fxaa-all) echo "--aa-mode fxaa --no-ssil --ssao-half --shadow-filter medium --shadow-distance 3500 --no-shadow-blend --volfog-size 64 --cloud-steps 48 --cloud-checker 2 --cloud-max-extent 960" ;;
    # the proposed rule itself (a build flag; see GraphicsQualityModel.UhdUltraBudgetProfile)
    uhd-ultra-budget) echo "--uhd-ultra-budget" ;;
    uhd-ultra-budget-keep-ao) echo "--uhd-ultra-budget --uhd-ultra-budget-mode keep-ao" ;;
    *) return 1 ;;
  esac
}

ALL_VARIANTS=(base aa-msaa2 aa-fxaa aa-smaa aa-none no-ssao ssao-half ssao-full before-l3 ssao-q2 no-ssil no-ssao-ssil no-glow
  no-volfog volfog-64 volfog-no-temporal no-clouds cloud-steps-48 cloud-light-4 cloud-checker-2
  cloud-scale-025 cloud-high no-shadows shadow-filter-medium shadow-filter-low shadow-atlas-2048
  shadow-atlas-8192 shadow-dist-3500 shadow-no-blend shadow-high no-structures no-forests
  no-forest-shadows no-canopy no-roadside-trees no-ground-detail no-rock-shader no-airfield-props
  no-draw-order no-near-detail hide-roof-furniture
  no-precip no-glass-refraction no-mirror no-cockpit-life hide-glass hide-cockpit-glass hide-cockpit rule-ao-off rule-ao-off-msaa2 rule-fxaa
  rule-fxaa-no-ssil rule-fxaa-ssao-half rule-smaa-no-ssil rule-msaa2-no-ssil rule-ao-off-shadow rule-ao-off-cloud
  rule-ao-off-all rule-msaa2-all rule-fxaa-all uhd-ultra-budget uhd-ultra-budget-keep-ao)

# Variants a running process can switch (no mirror / cockpit rebuild, no node hiding by material).
SWEEP_VARIANTS=(base aa-msaa2 aa-fxaa aa-none no-ssao ssao-half ssao-q2 no-ssil no-ssao-ssil no-glow no-volfog
  volfog-64 no-clouds cloud-steps-48 cloud-light-4 cloud-checker-2 cloud-scale-025 cloud-high no-shadows
  shadow-filter-medium shadow-filter-low shadow-atlas-2048 shadow-atlas-8192 shadow-dist-3500 shadow-no-blend
  shadow-high no-structures no-forests no-forest-shadows no-precip base-r2)

# clear / storm are the London sideways scenarios; any other name is a tools/pacing_bench.sh scenario.
scen_name() { case "$1" in clear|storm) echo "spit-side-london-$1" ;; *) echo "$1" ;; esac; }

usage() { sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//' >&2; }

[ "${1:-}" = --list ] && {
  for v in "${ALL_VARIANTS[@]}"; do printf '%-22s %s\n' "$v" "$(variant_flags "$v")"; done
  exit 0
}

MODE="${1:-}"; OUT="${2:-}"
case "$MODE" in ablate|sweep|profile|frames|report) ;; *) usage; exit 2 ;; esac
[ -n "$OUT" ] || { usage; exit 2; }
shift 2
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

if [ "$MODE" = report ]; then
  exec python3 "$ROOT/tools/gpu_attribution_report.py" "$OUT"
fi

QUALITIES=(); SCENARIOS=(); ONLY=(); SECONDS_LEN=12; RES=""; COUNT=6; CHUNK=14; SHOTS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --quality) QUALITIES+=("$2"); shift 2 ;;
    --scenario) SCENARIOS+=("$2"); shift 2 ;;
    --only) shift; while [ $# -gt 0 ] && [ "${1#--}" = "$1" ]; do ONLY+=("$1"); shift; done ;;
    --seconds) SECONDS_LEN="$2"; shift 2 ;;
    --res) RES="$2"; shift 2 ;;
    --count) COUNT="$2"; shift 2 ;;
    --chunk) CHUNK="$2"; shift 2 ;;
    --shots) SHOTS="$2"; shift 2 ;;
    *) echo "gpu_attribution.sh: unknown option '$1'" >&2; usage; exit 2 ;;
  esac
done
[ "${#QUALITIES[@]}" -gt 0 ] || QUALITIES=(ultra high)
[ "${#SCENARIOS[@]}" -gt 0 ] || SCENARIOS=(clear storm)
if [ "${#ONLY[@]}" -eq 0 ]; then
  case "$MODE" in ablate) ONLY=("${ALL_VARIANTS[@]}") ;; sweep) ONLY=("${SWEEP_VARIANTS[@]}") ;; *) ONLY=(base) ;; esac
fi
[ -n "${XDG_DATA_HOME:-}" ] || { echo "gpu_attribution.sh: set XDG_DATA_HOME to an absolute isolated profile directory" >&2; exit 2; }

for v in "${ONLY[@]}"; do
  variant_flags "${v%-r[0-9]*}" >/dev/null || { echo "gpu_attribution.sh: unknown variant '$v' (see --list)" >&2; exit 2; }
done

# GPU_ATTR_EXTRA="--weather 05-central-europe-convection" adds game flags to every run (a different sky).
EXTRA_ALL="${GPU_ATTR_EXTRA:-}"
[ -n "$RES" ] && export PACING_RESOLUTION="$RES"
tag_res=""
[ -n "$RES" ] && tag_res=".$RES"
[ "$MODE" = profile ] && export PACING_ENGINE_ARGS="--gpu-profile"
[ "$MODE" = frames ] && export PACING_ENGINE_ARGS="--fixed-fps 60"

if [ "$MODE" = sweep ]; then
  export PACING_RUN_TIMEOUT=900
  for scenario in "${SCENARIOS[@]}"; do
    for quality in "${QUALITIES[@]}"; do
      chunk=0; n=0; spec=""
      for variant in "${ONLY[@]}"; do
        flags="$(variant_flags "${variant%-r[0-9]*}")"
        # every chunk starts from the preset untouched, so each chunk carries its own reference
        if [ -z "$spec" ] && [ "$variant" != base ]; then spec="base="; n=1; fi
        spec="${spec:+$spec,}$variant=${flags// /:}"
        n=$((n + 1))
        if [ "$n" -ge "$CHUNK" ] || [ "$variant" = "${ONLY[${#ONLY[@]}-1]}" ]; then
          chunk=$((chunk + 1))
          tag="s-$chunk$tag_res"
          "$BENCH" "$OUT" --scenario "$(scen_name "$scenario")" --quality "$quality" --seconds 900 --warmup 2 \
            --extra "--gpu-sweep $spec${SHOTS:+ --gpu-sweep-shots $SHOTS/$scenario.$quality/c$chunk} $EXTRA_ALL" --suffix "$tag" 2>&1 | grep -E '^==|WARNING' || true
          grep '^\[gpu-sweep\]' "$OUT/$(scen_name "$scenario").$quality.vsync-off.$tag.log" | sed 's/^/   /'
          n=0; spec=""
        fi
      done
    done
  done
  python3 "$ROOT/tools/gpu_attribution_report.py" "$OUT" ${RES:+--res "$RES"}
  exit 0
fi

for scenario in "${SCENARIOS[@]}"; do
  for quality in "${QUALITIES[@]}"; do
    for variant in "${ONLY[@]}"; do
      flags="$(variant_flags "${variant%-r[0-9]*}")"
      suffix="$variant$tag_res"
      seconds="$SECONDS_LEN"
      warmup=8
      case "$MODE" in
        profile) suffix="p-$variant$tag_res"; seconds=22 ;;
        frames)
          # --fixed-fps 60 and the 20 ms pause before frame 600 make the dump start about 20 s after the
          # hand-off; the trace window (warm-up + seconds) only has to outlast it, then it quits the game.
          dump="$OUT/frames/$scenario.$quality.$variant"
          rm -rf "$dump"
          flags="$flags --frame-dump $dump --frame-dump-start 600 --frame-dump-count $COUNT"
          suffix="f-$variant$tag_res"; seconds=24 ;;
      esac
      "$BENCH" "$OUT" --scenario "$(scen_name "$scenario")" --quality "$quality" --seconds "$seconds" --warmup "$warmup" \
        --extra "$flags $EXTRA_ALL" --suffix "$suffix" 2>&1 | grep -E '^==|^   |WARNING' | grep -v '^trace' || true
    done
  done
done
[ "$MODE" = frames ] || python3 "$ROOT/tools/gpu_attribution_report.py" "$OUT"
