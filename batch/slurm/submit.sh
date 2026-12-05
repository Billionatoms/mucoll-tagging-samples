#!/bin/bash
# ---------------------------------------------------------------------------
# batch/slurm/submit.sh -- submit Slurm job arrays that call scripts/run_job.sh.
#
# Usage:
#   batch/slurm/submit.sh <sample|all> <mass|all> [options]
#     --mode reco|ntuple     (default reco)
#     --range A-B            file indices (default 0-3999)
#     --max-running N        array concurrency limit (default 100; a Lustre
#                            read throttle as much as a CPU limit)
#     --nevt N               events per file (default -1 = all)
#     --min-ndf N            MinNdf of FilterTrk_jets (default 17); outputs go to
#                            reco_minndfN/ and ntuples_minndfN/ (see run_job.sh)
#     --sim-dir DIR          reco: read the sim files from DIR (one sample only)
#     --keep-truth           reco: keep SimTrackerHits and seeds (see run_job.sh);
#                            outputs in reco[_minndfN]_truth/
#     --seed-rmax R          reco: seed-layer pilot, the first CKF pass also seeds
#                            from the inner-tracker layers inside R = 360 or 560 mm;
#                            outputs in reco[_minndfN]_seedrR[_truth]/
#     --ckf-init SPEC        reco: CKF starting-uncertainty scan (see run_job.sh),
#                            e.g. relp1, ang0.3; outputs in reco[...]_ckfSPEC[_truth]/
#     --outer-pass           reco: extra CKF pass seeded from the IT barrel layers,
#                            ndf > 9, no vertex hit, merged into the jet tracks
#                            (see run_job.sh); outputs in reco[...]_outer[_truth]/
#     --overlay full|trimmed reco: BIB overlay (see run_job.sh). One signal event per
#                            job, so --nevt defaults to 1 here; outputs in
#                            reco[...]_bib[_truth]/ or reco[...]_bibtrim[_truth]/.
#                            Resources: partition long (general stops at 8 h),
#                            2 days, 4 CPU, 128 GB (pilot sizing, not measured;
#                            check MaxRSS with sacct and lower it).
#     --site S               site config (default artemis)
#     --dry-run              print the sbatch commands only
#   Extra sbatch options can be passed in SBATCH_EXTRA, e.g.
#     SBATCH_EXTRA="--partition=long --account=epp" batch/slurm/submit.sh all all
#
# Logs: logs/slurm/<mode>_<sample>_<mass>_<jobid>_<task>.{out,err}
# Resources per mode are set below (reco: 4 h, 4 CPU, 8 GB; reco with BIB: partition
# long, 2 days, 4 CPU, 128 GB; ntuple: 30 min,
# 1 CPU, 4 GB -- 25 events take about 10 s in ntuple mode).
# ---------------------------------------------------------------------------
set -euo pipefail
MTS_TAG=slurm
source "$(dirname "${BASH_SOURCE[0]}")/../../scripts/common.sh"

MODE=reco; RANGE=0-3999; MAXRUN=100; NEVT=-1; SITE=artemis; DRY=0; MIN_NDF=""; SIM_DIR=""; KEEP_TRUTH=0; SEED_RMAX=""; CKF_INIT=""; OUTER=0; OVERLAY_OPT=""; POS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="$2"; shift 2 ;;
    --range) RANGE="$2"; shift 2 ;;
    --max-running) MAXRUN="$2"; shift 2 ;;
    --nevt) NEVT="$2"; shift 2 ;;
    --min-ndf) MIN_NDF="$2"; shift 2 ;;
    --sim-dir) SIM_DIR="$2"; shift 2 ;;
    --keep-truth) KEEP_TRUTH=1; shift ;;
    --seed-rmax) SEED_RMAX="$2"; shift 2 ;;
    --ckf-init) CKF_INIT="$2"; shift 2 ;;
    --outer-pass) OUTER=1; shift ;;
    --overlay) OVERLAY_OPT="$2"; shift 2 ;;
    --site) SITE="$2"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) sed -n '2,39p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) POS+=("$1"); shift ;;
  esac
done
[[ ${#POS[@]} -eq 2 ]] || die "usage: $0 <sample|all> <mass|all> [--mode reco|ntuple] [--range A-B] ..."
[[ "$MODE" == reco || "$MODE" == ntuple ]] || die "--mode must be reco or ntuple"
[[ "$RANGE" =~ ^[0-9]+-[0-9]+$ ]] || die "--range must look like 0-3999"
[[ -n "${SLURM_JOB_ID:-}" ]] && die "do not run the submitter inside a Slurm job"
[[ -z "$MIN_NDF" || "$MIN_NDF" =~ ^[0-9]+$ ]] || die "--min-ndf must be a number"
[[ -z "$SEED_RMAX" || "$SEED_RMAX" == 360 || "$SEED_RMAX" == 560 ]] || die "--seed-rmax must be 360 or 560"
[[ -z "$SEED_RMAX" || "$MODE" == reco ]] || die "--seed-rmax is for --mode reco"
[[ -z "$CKF_INIT" || "$MODE" == reco ]] || die "--ckf-init is for --mode reco"
[[ "$OUTER" == 0 || "$MODE" == reco ]] || die "--outer-pass is for --mode reco"
[[ -z "$CKF_INIT" || "$CKF_INIT" =~ ^((relp|ang|phi|lam)[0-9]*\.?[0-9]+)(_((relp|ang|phi|lam)[0-9]*\.?[0-9]+))*$ ]] \
  || die "--ckf-init must look like relp1, ang0.3 or relp1_ang0.3"

[[ -z "$OVERLAY_OPT" || "$OVERLAY_OPT" == none || "$OVERLAY_OPT" == full || "$OVERLAY_OPT" == trimmed ]] \
  || die "--overlay must be none, full or trimmed"
[[ -z "$OVERLAY_OPT" || "$OVERLAY_OPT" == none || "$MODE" == reco ]] || die "--overlay is for --mode reco"
if [[ -n "$OVERLAY_OPT" && "$OVERLAY_OPT" != none ]]; then
  [[ "$NEVT" == -1 ]] && NEVT=1
  [[ "$NEVT" == 1 ]] || die "--overlay $OVERLAY_OPT runs one signal event per job (--nevt 1)"
fi

if [[ "$MODE" == reco && -n "$OVERLAY_OPT" && "$OVERLAY_OPT" != none ]]; then
                               RES=(--partition=long --time=2-00:00:00 --cpus-per-task=4 --mem=128G)
elif [[ "$MODE" == reco ]]; then RES=(--time=04:00:00 --cpus-per-task=4 --mem=8G)
else                           RES=(--time=00:30:00 --cpus-per-task=1 --mem=4G); fi

samples=("${POS[0]}"); [[ "${POS[0]}" == all ]] && samples=("${SAMPLES[@]}")
masses=("${POS[1]}");  [[ "${POS[1]}" == all ]] && masses=("${MASSES[@]}")

# Fail early (on the login node) rather than in thousands of jobs.
MTS_SITE="$SITE" mts_load_site
[[ "$DRY" == 1 ]] || mts_check_library
if [[ "$OVERLAY_OPT" == full || "$OVERLAY_OPT" == trimmed ]]; then
  bib="$BIB_SIM_DIR"; [[ "$OVERLAY_OPT" == trimmed ]] && bib="$BIB_TRIM_DIR"
  [[ -n "$bib" ]] || die "--overlay $OVERLAY_OPT: no BIB folder set for site $SITE (BIB_SIM_DIR / BIB_TRIM_DIR)"
  n=$(find "$bib" -maxdepth 1 -name '*.slcio' -size +0 2>/dev/null | wc -l) || true
  want=13; [[ "$OVERLAY_OPT" == trimmed ]] && want=5
  [[ "$n" -ge "$want" ]] || die "--overlay $OVERLAY_OPT: found $n non-empty .slcio files in $bib, expected $want (copy still running?)"
fi
if [[ -n "$SIM_DIR" ]]; then
  [[ "$MODE" == reco ]] || die "--sim-dir is for --mode reco"
  [[ "${#samples[@]}" == 1 && "${#masses[@]}" == 1 ]] || die "--sim-dir needs one sample and one mass"
  [[ -d "$SIM_DIR" ]] || die "sim folder not found: $SIM_DIR"
  q="${samples[0]%%_*}"; A="${RANGE%-*}"; B="${RANGE#*-}"; miss=0
  for i in $(seq "$A" "$B"); do
    [[ -f "$SIM_DIR/sim_${q}_${masses[0]}_$(printf '%05d' "$i").slcio" ]] || miss=$((miss+1))
  done
  [[ "$miss" == 0 ]] || ylw "[slurm] $miss of the sim files for $RANGE are missing in $SIM_DIR; those tasks will fail"
fi

LOGDIR="$MTS_REPO/logs/slurm"; mkdir -p "$LOGDIR"
for s in "${samples[@]}"; do
  for m in "${masses[@]}"; do
    mts_check_sample "$s" "$m"
    tag="${MODE}${MIN_NDF:+_minndf$MIN_NDF}${SEED_RMAX:+_seedr$SEED_RMAX}${CKF_INIT:+_ckf$CKF_INIT}$([[ "$OUTER" == 1 ]] && echo _outer || true)$([[ "$OVERLAY_OPT" == full ]] && echo _bib || true)$([[ "$OVERLAY_OPT" == trimmed ]] && echo _bibtrim || true)$([[ "$KEEP_TRUTH" == 1 ]] && echo _truth || true)"  # || true: a false [[ ]] would end the script under set -e
    cmd=(sbatch --job-name="mts_${tag}_${s%%_*}_${m}" --array="${RANGE}%${MAXRUN}"
         --nodes=1 --ntasks=1 "${RES[@]}"
         --output="$LOGDIR/${tag}_${s}_${m}_%A_%a.out" --error="$LOGDIR/${tag}_${s}_${m}_%A_%a.err"
         --export="ALL,MTS_REPO_DIR=$MTS_REPO,MTS_SITE=$SITE,MTS_SAMPLE=$s,MTS_MASS=$m,MTS_MODE=$MODE,MTS_NEVT=$NEVT,MTS_MIN_NDF=$MIN_NDF,MTS_SIM_DIR=$SIM_DIR,MTS_KEEP_TRUTH=$KEEP_TRUTH,MTS_SEED_RMAX=$SEED_RMAX,MTS_CKF_INIT=$CKF_INIT,MTS_OUTER_PASS=$OUTER,MTS_OVERLAY=$OVERLAY_OPT"
         ${SBATCH_EXTRA:-} "$MTS_REPO/batch/slurm/job.sh")
    if [[ "$DRY" == 1 ]]; then echo "${cmd[*]}"; else "${cmd[@]}"; fi
  done
done
