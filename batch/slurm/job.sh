#!/bin/bash
# Slurm array task: one file per task. Submitted by batch/slurm/submit.sh,
# which sets MTS_SITE, MTS_SAMPLE, MTS_MASS, MTS_MODE, MTS_NEVT, and optionally
# MTS_MIN_NDF, MTS_SIM_DIR, MTS_KEEP_TRUTH, MTS_SEED_RMAX, MTS_CKF_INIT, MTS_OUTER_PASS
# and MTS_OVERLAY.
set -euo pipefail
: "${MTS_SAMPLE:?}" "${MTS_MASS:?}" "${MTS_MODE:?}" "${SLURM_ARRAY_TASK_ID:?}"
# Slurm runs a copy of this script from its spool directory, so $0 does not
# point into the repo; the submitter passes the repo path in MTS_REPO_DIR.
REPO="${MTS_REPO_DIR:?}"
ARGS=("$MTS_SAMPLE" "$MTS_MASS" "$SLURM_ARRAY_TASK_ID" --mode "$MTS_MODE" --nevt "${MTS_NEVT:--1}")
[[ -n "${MTS_MIN_NDF:-}" ]] && ARGS+=(--min-ndf "$MTS_MIN_NDF")
[[ -n "${MTS_SIM_DIR:-}" ]] && ARGS+=(--sim-dir "$MTS_SIM_DIR")
[[ "${MTS_KEEP_TRUTH:-0}" == 1 ]] && ARGS+=(--keep-truth)
[[ -n "${MTS_SEED_RMAX:-}" ]] && ARGS+=(--seed-rmax "$MTS_SEED_RMAX")
[[ -n "${MTS_CKF_INIT:-}" ]] && ARGS+=(--ckf-init "$MTS_CKF_INIT")
[[ "${MTS_OUTER_PASS:-0}" == 1 ]] && ARGS+=(--outer-pass)
[[ -n "${MTS_OVERLAY:-}" ]] && ARGS+=(--overlay "$MTS_OVERLAY")
exec "$REPO/scripts/run_job.sh" "${ARGS[@]}"
