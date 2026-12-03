#!/bin/bash
# Slurm array task: sim -> reco -> ntuple for one chunk of 25 generated events.
# Submitted by batch/slurm/submit_chain.sh, which sets MTS_SITE, MTS_SAMPLE,
# MTS_GEN_DIR, MTS_KEEP_SIM, MTS_OUTER_PASS, MTS_KEEP_TRUTH, SCRATCH_ROOT and CHAIN_TMP.
set -euo pipefail
: "${MTS_SAMPLE:?}" "${SLURM_ARRAY_TASK_ID:?}"
# Slurm runs a copy of this script from its spool directory, so $0 does not
# point into the repo; the submitter passes the repo path in MTS_REPO_DIR.
REPO="${MTS_REPO_DIR:?}"
ARGS=("$MTS_SAMPLE" "$SLURM_ARRAY_TASK_ID")
[[ -n "${MTS_GEN_DIR:-}" ]] && ARGS+=(--gen-dir "$MTS_GEN_DIR")
[[ "${MTS_KEEP_SIM:-0}" == 1 ]] && ARGS+=(--keep-sim)
[[ "${MTS_OUTER_PASS:-0}" == 1 ]] && ARGS+=(--outer-pass)
[[ "${MTS_KEEP_TRUTH:-0}" == 1 ]] && ARGS+=(--keep-truth)
exec "$REPO/scripts/run_chain.sh" "${ARGS[@]}"
