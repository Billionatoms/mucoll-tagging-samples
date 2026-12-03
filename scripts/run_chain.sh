#!/bin/bash
# ---------------------------------------------------------------------------
# run_chain.sh -- sim -> reco -> ntuple for ONE chunk of 25 generated events,
# keeping only the reco and ntuple files.
#
# Usage:
#   MTS_SITE=<site> scripts/run_chain.sh <sample> <index> [options]
#     <sample>   bb_schannel | cc_schannel | qq_schannel | tc_signal
#     <index>    chunk index = sim/reco/ntuple file index, e.g. 0 -> _00000
#   options:
#     --gen-dir DIR     read the generator files gen_<q>_incl_NNNN.{hepmc3,json}
#                       from DIR instead of $GEN_ROOT/<sample dir>/gen, e.g. the
#                       copies on /research
#     --nevt N          simulate only the first N events of the chunk (tests)
#     --keep-sim        keep the sim file (moved to $OUT_ROOT/<sample dir>/sim)
#     --force           redo even if the reco and ntuple already exist
#     --outer-pass      reco with the outer CKF pass (run_job.sh --outer-pass);
#                       outputs in reco_outer/ and ntuples_outer/
#     --keep-truth      keep SimTrackerHits and seeds in the reco (run_job.sh
#                       --keep-truth); outputs in reco[_outer]_truth/
#
# It runs the two existing steps unchanged:
#   1. scripts/run_sim.sh            gen chunk -> sim file, checked event by event
#                                    against the HepMC3 file
#   2. scripts/run_job.sh --mode reco  sim file -> reco slcio + ntuple, ntuple checked
# with DATA_ROOT pointed at a per-chunk folder under $CHAIN_TMP, so the sim file
# never lands in the sample's sim/ folder. The outputs go where run_job.sh always
# puts them, $OUT_ROOT/<sample dir>/{reco,ntuples}/ (or the reco_outer[_truth]/ and
# ntuples_outer[_truth]/ folders with --outer-pass / --keep-truth, named as run_job.sh
# names them). The sim provenance (sim and generator seeds, input file and checksum)
# is kept next to the reco file as <reco folder>/sim_<q>_incl_NNNNN.json.
#
# The sim file is deleted only after the reco and ntuple are published. If the
# reco fails, the sim file stays in $CHAIN_TMP and a rerun goes straight to the
# reco. A 25-event sim file is 6-7 GB, so CHAIN_TMP and SCRATCH_ROOT must be on a
# large shared disk (Lustre on Artemis), not a node's /tmp: concurrent jobs filled
# node-local disks in the November 2026 cc and qq sims.
#
# Chunk <index> is events 25*(index mod 400) .. +24 of generator file index/400
# (EVENTS_PER_JOB=10000, SIM_EVENTS=25 in generation/processes/<sample>/process.env).
# ---------------------------------------------------------------------------
set -euo pipefail
MTS_TAG=chain
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

GEN_DIR_OPT=""; NEVT=""; KEEP_SIM=0; FORCE="${FORCE:-0}"; OUTER=0; KEEP_TRUTH=0; POS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --gen-dir) GEN_DIR_OPT="$2"; shift 2 ;;
    --nevt) NEVT="$2"; shift 2 ;;
    --keep-sim) KEEP_SIM=1; shift ;;
    --force) FORCE=1; shift ;;
    --outer-pass) OUTER=1; shift ;;
    --keep-truth) KEEP_TRUTH=1; shift ;;
    -h|--help) sed -n '2,41p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) POS+=("$1"); shift ;;
  esac
done
[[ ${#POS[@]} -eq 2 ]] || die "usage: $0 <sample> <index> [--gen-dir DIR] [--nevt N] [--keep-sim] [--force] [--outer-pass] [--keep-truth]"
SAMPLE="${POS[0]}"; INDEX="${POS[1]}"
[[ "$INDEX" =~ ^[0-9]+$ ]] || die "index must be a number"
[[ " ${GEN_SAMPLES[*]} " == *" $SAMPLE "* ]] || die "run_chain.sh is for the generated samples: ${GEN_SAMPLES[*]}"

# The site's own roots: generator input and final outputs stay where they are.
mts_load_site
: "${GEN_ROOT:?GEN_ROOT not set by site config}"
REAL_GEN_ROOT="$GEN_ROOT"; REAL_OUT_ROOT="$OUT_ROOT"
CHAIN_TMP="${CHAIN_TMP:-$DATA_ROOT/_chain_tmp}"
mts_sample_dirs "$SAMPLE" "$GEN_BIN"
Q="${SAMPLE%%_*}"
IDX=$(( 10#$INDEX ))
STEM="${Q}_${GEN_BIN}_$(printf '%05d' "$IDX")"
# Output folders as run_job.sh names them (its suffix order: _outer, then _truth).
SUFFIX=""
[[ "$OUTER" == 1 ]] && SUFFIX+="_outer"
[[ "$KEEP_TRUTH" == 1 ]] && SUFFIX+="_truth"
OUT_RECO="$REAL_OUT_ROOT/$SAMPLE_DIR/${RECO_SUBDIR}${SUFFIX}/reco_${STEM}.slcio"
OUT_TUPLE="$REAL_OUT_ROOT/$SAMPLE_DIR/${TUPLE_SUBDIR}${SUFFIX}/tuples_${STEM}.root"
OUT_SIMJSON="$REAL_OUT_ROOT/$SAMPLE_DIR/${RECO_SUBDIR}${SUFFIX}/sim_${STEM}.json"

echo "========================================================================"
info "site $MTS_SITE | $SAMPLE chunk $IDX | host $(hostname)"
info "gen    : ${GEN_DIR_OPT:-$REAL_GEN_ROOT/$SAMPLE_DIR/gen}"
info "reco   : $OUT_RECO"
info "ntuple : $OUT_TUPLE"
info "tmp    : $CHAIN_TMP/$STEM   scratch: $SCRATCH_ROOT"
echo "========================================================================"

if [[ "$FORCE" != 1 ]] && mts_exists "$OUT_RECO" && mts_exists "$OUT_TUPLE"; then
  grn "[chain] SKIP: reco and ntuple already exist (use --force to redo)"; exit 0
fi
is_remote "$CHAIN_TMP" && die "CHAIN_TMP must be a local or mounted path, not $CHAIN_TMP"

# Per-chunk data root: <tmp>/<STEM>/<sample dir>/sim/ holds the sim file between
# the two steps. With --gen-dir, <tmp>/<STEM>/genroot/<sample dir>/gen links to it.
TMP="$CHAIN_TMP/$STEM"
mkdir -p "$TMP/$SAMPLE_DIR/sim"
GEN_ROOT_USE="$REAL_GEN_ROOT"
EXTRA_BINDS="$TMP"
if [[ -n "$GEN_DIR_OPT" ]]; then
  [[ -d "$GEN_DIR_OPT" ]] || die "--gen-dir $GEN_DIR_OPT is not a directory"
  GEN_DIR_OPT="$(cd "$GEN_DIR_OPT" && pwd -P)"
  mkdir -p "$TMP/genroot/$SAMPLE_DIR"
  ln -sfn "$GEN_DIR_OPT" "$TMP/genroot/$SAMPLE_DIR/gen"
  GEN_ROOT_USE="$TMP/genroot"
  EXTRA_BINDS="$TMP $GEN_DIR_OPT"
fi
BINDS_USE="$BINDS $EXTRA_BINDS"
SIM_FILE="$TMP/$SAMPLE_DIR/sim/sim_${STEM}.slcio"
SIM_JSON="$TMP/$SAMPLE_DIR/sim/sim_${STEM}.json"
START=$(date +%s)

# --- 1. sim (skipped by run_sim.sh if a checked sim file is already in TMP) ---------
SIM_ARGS=("$SAMPLE" "$IDX"); [[ -n "$NEVT" ]] && SIM_ARGS+=(--nevt "$NEVT")
DATA_ROOT="$TMP" GEN_ROOT="$GEN_ROOT_USE" OUT_ROOT="$TMP" RECO_ROOT="$TMP" BINDS="$BINDS_USE" \
  "$MTS_REPO/scripts/run_sim.sh" "${SIM_ARGS[@]}" 2>&1 | tee "$TMP/sim.log"
if [[ ! -s "$SIM_FILE" ]]; then
  # run_sim.sh exits 0 without a sim file only when the chunk lies past the end of
  # its generator file (it prints "... holds N events, none from M on").
  if grep -q "none from" "$TMP/sim.log"; then
    ylw "[chain] chunk $IDX lies past the end of its generator file: nothing to do"
    rm -rf "$TMP"; exit 0
  fi
  die "run_sim.sh left no sim file in $TMP; if config/site.local.env sets DATA_ROOT, GEN_ROOT, OUT_ROOT or BINDS, write it as VAR=\"\${VAR:-...}\" so the chain can override it"
fi

# --- 2. reco + ntuple, published straight to the real output root --------------------
JOB_ARGS=("$SAMPLE" "$GEN_BIN" "$IDX" --mode reco --nevt -1); [[ "$FORCE" == 1 ]] && JOB_ARGS+=(--force)
[[ "$OUTER" == 1 ]] && JOB_ARGS+=(--outer-pass)
[[ "$KEEP_TRUTH" == 1 ]] && JOB_ARGS+=(--keep-truth)
DATA_ROOT="$TMP" OUT_ROOT="$REAL_OUT_ROOT" RECO_ROOT="$REAL_OUT_ROOT" BINDS="$BINDS_USE" \
  "$MTS_REPO/scripts/run_job.sh" "${JOB_ARGS[@]}"
mts_exists "$OUT_RECO" && mts_exists "$OUT_TUPLE" \
  || die "reco or ntuple missing after run_job.sh; the sim file stays in $TMP for a rerun"

# --- 3. keep the sim provenance, drop (or keep) the sim file --------------------------
# With --gen-dir, run_sim.sh recorded the input through the temporary link; record
# the real generator folder instead (the checksum is unchanged).
if [[ -n "$GEN_DIR_OPT" ]]; then
  sed -i "s|$TMP/genroot/$SAMPLE_DIR/gen|$GEN_DIR_OPT|g" "$SIM_JSON"
fi
mts_publish "$SIM_JSON" "$OUT_SIMJSON" || die "could not publish $OUT_SIMJSON"
if [[ "$KEEP_SIM" == 1 ]]; then
  mts_publish "$SIM_FILE" "$REAL_OUT_ROOT/$SAMPLE_DIR/sim/sim_${STEM}.slcio" || die "could not keep the sim file"
  mts_publish "$SIM_JSON" "$REAL_OUT_ROOT/$SAMPLE_DIR/sim/sim_${STEM}.json" || die "could not keep the sim provenance"
fi
rm -rf "$TMP"
grn "[chain] SUCCESS $SAMPLE $STEM ($(( $(date +%s) - START ))s, sim $([[ "$KEEP_SIM" == 1 ]] && echo kept || echo deleted))"
