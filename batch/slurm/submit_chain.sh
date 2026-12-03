#!/bin/bash
# ---------------------------------------------------------------------------
# batch/slurm/submit_chain.sh -- submit a Slurm job array that runs
# sim -> reco -> ntuple (scripts/run_chain.sh) for chunks of 25 generated events,
# keeping only the reco and ntuple files.
#
# Usage:
#   batch/slurm/submit_chain.sh <sample> --range A-B [options]
#     <sample>               bb_schannel | cc_schannel | qq_schannel | tc_signal
#     --range A-B            chunk indices; generator file j holds chunks
#                            400*j .. 400*j+399 (10,000 events, 25 per chunk)
#     --gen-dir DIR          read the generator files from DIR (default: the site's
#                            GEN_ROOT/<sample dir>/gen)
#     --keep-sim             also keep the sim files
#     --outer-pass           reco with the outer CKF pass (run_job.sh --outer-pass);
#                            outputs in reco_outer/ and ntuples_outer/
#     --keep-truth           keep SimTrackerHits and seeds in the reco;
#                            outputs in reco[_outer]_truth/
#     --max-running N        array concurrency limit (default 100)
#     --site S               site config (default artemis)
#     --dry-run              print the sbatch command only
#   Extra sbatch options in SBATCH_EXTRA override the defaults below.
#
# Scratch: each chunk needs room for two copies of its sim file (6-7 GB each)
# while it runs. SCRATCH_ROOT (ddsim and k4run work directories) and CHAIN_TMP (the
# sim file between the two steps) default to Lustre on Artemis:
#   SCRATCH_ROOT=/mnt/lustre/scratch/epp/$USER/mts_work
#   CHAIN_TMP=$DATA_ROOT/_chain_tmp
# Set either in the environment to change it. Node-local /tmp filled up when many
# sim jobs shared a node in November 2026.
#
# Resources: 4 CPU, 16 GB, 8 h. ddsim took about 50 min per 25 events on the
# laptop and needs up to 16 GB for the heaviest dijet events; the reco takes about
# 10 min and 10 GB. Check the time on a few chunks before submitting thousands.
#
# Logs: logs/slurm/chain_<sample>_<jobid>_<task>.{out,err}
# ---------------------------------------------------------------------------
set -euo pipefail
MTS_TAG=slurm
source "$(dirname "${BASH_SOURCE[0]}")/../../scripts/common.sh"

RANGE=""; GEN_DIR=""; KEEP_SIM=0; OUTER=0; KEEP_TRUTH=0; MAXRUN=100; SITE=artemis; DRY=0; POS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --range) RANGE="$2"; shift 2 ;;
    --gen-dir) GEN_DIR="$2"; shift 2 ;;
    --keep-sim) KEEP_SIM=1; shift ;;
    --outer-pass) OUTER=1; shift ;;
    --keep-truth) KEEP_TRUTH=1; shift ;;
    --max-running) MAXRUN="$2"; shift 2 ;;
    --site) SITE="$2"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) sed -n '2,37p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) POS+=("$1"); shift ;;
  esac
done
[[ ${#POS[@]} -eq 1 ]] || die "usage: $0 <sample> --range A-B [--gen-dir DIR] [--keep-sim] [--outer-pass] [--keep-truth] [--max-running N] [--dry-run]"
SAMPLE="${POS[0]}"
[[ "$RANGE" =~ ^[0-9]+-[0-9]+$ ]] || die "--range A-B is required"
[[ -n "${SLURM_JOB_ID:-}" ]] && die "do not run the submitter inside a Slurm job"

# Fail early (on the login node) rather than in hundreds of jobs.
USER_SCRATCH="${SCRATCH_ROOT:-}"      # the site default is the node's /tmp; see the header
MTS_SITE="$SITE" mts_load_site
[[ " ${GEN_SAMPLES[*]} " == *" $SAMPLE "* ]] || die "unknown sample '$SAMPLE' (expected: ${GEN_SAMPLES[*]})"
[[ -f "$IMAGE" ]] || die "IMAGE not found: $IMAGE"
[[ "$DRY" == 1 ]] || mts_check_library
mts_sample_dirs "$SAMPLE" "$GEN_BIN"
GDIR="${GEN_DIR:-$GEN_ROOT/$SAMPLE_DIR/gen}"
[[ -d "$GDIR" ]] || die "generator folder not found: $GDIR"
Q="${SAMPLE%%_*}"
A="${RANGE%-*}"; B="${RANGE#*-}"
for j in $(seq $(( A / 400 )) $(( B / 400 ))); do
  f="$GDIR/gen_${Q}_${GEN_BIN}_$(printf '%04d' "$j").hepmc3"
  [[ -f "$f" && -f "${f%.hepmc3}.json" ]] || die "generator file $f (or its .json) missing for chunks $(( 400*j ))-$(( 400*j+399 ))"
done
if [[ "$SITE" == artemis ]]; then
  SCRATCH_ROOT="${USER_SCRATCH:-/mnt/lustre/scratch/epp/$USER/mts_work}"
fi
CHAIN_TMP="${CHAIN_TMP:-$DATA_ROOT/_chain_tmp}"
mkdir -p "$SCRATCH_ROOT" "$CHAIN_TMP"

LOGDIR="$MTS_REPO/logs/slurm"; mkdir -p "$LOGDIR"
TAG="$([[ "$OUTER" == 1 ]] && echo _outer || true)$([[ "$KEEP_TRUTH" == 1 ]] && echo _truth || true)"  # || true: see submit.sh
cmd=(sbatch --job-name="mts_chain_${SAMPLE}${TAG}" --array="${RANGE}%${MAXRUN}"
     --nodes=1 --ntasks=1 --time=08:00:00 --cpus-per-task=4 --mem=16G
     --output="$LOGDIR/chain_${SAMPLE}${TAG}_%A_%a.out" --error="$LOGDIR/chain_${SAMPLE}${TAG}_%A_%a.err"
     --export="ALL,MTS_REPO_DIR=$MTS_REPO,MTS_SITE=$SITE,MTS_SAMPLE=$SAMPLE,MTS_GEN_DIR=$GEN_DIR,MTS_KEEP_SIM=$KEEP_SIM,MTS_OUTER_PASS=$OUTER,MTS_KEEP_TRUTH=$KEEP_TRUTH,SCRATCH_ROOT=$SCRATCH_ROOT,CHAIN_TMP=$CHAIN_TMP"
     ${SBATCH_EXTRA:-} "$MTS_REPO/batch/slurm/chain_job.sh")
info "sample $SAMPLE, chunks $RANGE, generator files from $GDIR"
info "outputs under $OUT_ROOT/$SAMPLE_DIR/{${RECO_SUBDIR},${TUPLE_SUBDIR}}${TAG}; scratch $SCRATCH_ROOT; sim between steps in $CHAIN_TMP"
if [[ "$DRY" == 1 ]]; then echo "${cmd[*]}"; else "${cmd[@]}"; fi
