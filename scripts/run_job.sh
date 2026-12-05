#!/bin/bash
# ---------------------------------------------------------------------------
# run_job.sh -- process ONE file of one sample and mass bin.
#
# Used directly for local runs and by the Slurm and HTCondor wrappers.
#
#   --mode reco    sim -> reco slcio + ntuple (full reco_steer_jets.py chain)
#   --mode ntuple  existing reco slcio -> ntuple only (ntuple_only.py)
#
# Usage:
#   MTS_SITE=<site> scripts/run_job.sh <sample> <mass> <index> [options]
#     <sample>   bb_dijet | cc_dijet | qq_dijet, or a generated sample
#                (bb_schannel | cc_schannel | qq_schannel | tc_signal)
#     <mass>     m0_100 | m100_1000 | m1000_5000, or incl for a generated sample
#     <index>    file index, e.g. 0 -> _00000
#   options:
#     --mode reco|ntuple   (default reco)
#     --nevt N             events to process (default -1 = all)
#     --force              redo even if the outputs already exist
#     --keep-workdir       keep the scratch work directory for debugging
#     --min-ndf N          MinNdf of FilterTrk_jets (the reco default is 17, i.e.
#                          ndf >= 18). Outputs go to reco_minndfN/ and
#                          ntuples_minndfN/ (recoSig_minndfN/ and <ntuple>_minndfN/
#                          for the official samples), never over the nominal files;
#                          with --mode ntuple it reads reco_minndfN/.
#     --sim-dir DIR        reco mode: read sim_<stem>.slcio from DIR instead of
#                          $DATA_ROOT/<sample dir>/sim, e.g. the copies on /research
#     --keep-truth         reco mode: keep the SimTrackerHits and the CKF seeds
#                          (SeedTracks) in the reco slcio, for truth-linked tracking
#                          studies. Outputs go to reco[_minndfN]_truth/ and
#                          ntuples[_minndfN]_truth/; the files are larger.
#     --seed-rmax R        seed-layer pilot (2 Dec 2026 meeting): the first CKF pass
#                          also seeds from the inner-tracker layers inside R mm,
#                          R = 360 or 560 (default: vertex layers only, RMax 150).
#                          Outputs go to reco_seedrR/ and ntuples_seedrR/ (with
#                          --min-ndf / --keep-truth: reco_minndfN_seedrR_truth/);
#                          with --mode ntuple it reads reco_seedrR/.
#     --ckf-init SPEC      CKF starting-uncertainty scan (3 Dec 2026): sets
#                          InitialTrackError_RelP/_Phi/_Lambda of CKFTrackingNoIl,
#                          SPEC = tokens relp<X>, ang<deg>, phi<deg>, lam<deg> joined
#                          by "_" (e.g. relp1, ang0.3, relp1_ang0.3). Outputs go to
#                          reco_ckfSPEC/ and ntuples_ckfSPEC/ (after any _minndfN,
#                          _seedrR; _truth last).
#     --outer-pass         second CKF pass seeded from the IT barrel layers (164/354/
#                          554 mm), filtered with ndf > 9 and no vertex-hit
#                          requirement, merged into the jet tracks before Refit
#                          (3 Dec 2026). Outputs go to reco_outer/ and ntuples_outer/
#                          (after any _minndfN, _seedrR, _ckfSPEC; _truth last).
#     --overlay MODE       reco mode: BIB overlay, none (default, or $OVERLAY), full
#                          (OverlayBIB: all 13,333 events of $BIB_SIM_DIR, mounted at
#                          the steering's /MuSIC10TeV/BIB_SIM) or trimmed
#                          (OverlayTrimmed: the 5 files of $BIB_TRIM_DIR, linked into
#                          the work directory as BIB_TRIM/). Both modes use every
#                          BIB event for each signal event and do not reuse files
#                          (AllowReusingBackgroundFiles false), so the processor stops
#                          the run after one signal event: they need --nevt 1, one
#                          event per job. Outputs go to reco[...]_bib/ (full) or
#                          reco[...]_bibtrim/ (trimmed), after _outer, before _truth.
#
# Paths come from config/sites/$MTS_SITE.env; any of DATA_ROOT, RECO_ROOT,
# OUT_ROOT may be a local path or a root:// URL. Under each root an official
# sample lives in <sample>/<mass>/{sim,recoSig,ntuple} and a generated one in its
# GEN_SAMPLE_DIRS entry/{sim,reco,ntuples} (scripts/common.sh). Remote inputs are staged to the
# work directory with xrdcp; remote outputs are copied back with xrdcp.
#
# Each job runs k4run in its own work directory (with a conf/ symlink the
# steering needs), so nothing is written into the repo.
#
# The ntuple is validated before it is published (k4run exit code, the local
# LCTuple library was loaded, JET_kt and TrueJets filled, nmcp present) and gets
# a TNamed "mts_provenance" (JSON: repo and LCTuple commits, image, input, ...).
# On any failure nothing is published and the job exits non-zero.
# ---------------------------------------------------------------------------
set -euo pipefail
MTS_TAG=job
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

MODE=reco; NEVT=-1; FORCE="${FORCE:-0}"; KEEP_WORKDIR="${KEEP_WORKDIR:-0}"; MIN_NDF=""; SIM_DIR=""; KEEP_TRUTH=0; SEED_RMAX=""; CKF_INIT=""; OUTER=0; OVERLAY_OPT=""; POS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="$2"; shift 2 ;;
    --nevt) NEVT="$2"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --keep-workdir) KEEP_WORKDIR=1; shift ;;
    --min-ndf) MIN_NDF="$2"; shift 2 ;;
    --sim-dir) SIM_DIR="$2"; shift 2 ;;
    --keep-truth) KEEP_TRUTH=1; shift ;;
    --seed-rmax) SEED_RMAX="$2"; shift 2 ;;
    --ckf-init) CKF_INIT="$2"; shift 2 ;;
    --outer-pass) OUTER=1; shift ;;
    --overlay) OVERLAY_OPT="$2"; shift 2 ;;
    -h|--help) sed -n '2,72p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) POS+=("$1"); shift ;;
  esac
done
[[ ${#POS[@]} -eq 3 ]] || die "usage: $0 <sample> <mass> <index> [--mode reco|ntuple] [--nevt N] [--force]"
SAMPLE="${POS[0]}"; MASS="${POS[1]}"; INDEX="${POS[2]}"
[[ "$MODE" == reco || "$MODE" == ntuple ]] || die "--mode must be reco or ntuple"
[[ "$INDEX" =~ ^[0-9]+$ ]] || die "index must be a number"
[[ -z "$MIN_NDF" || "$MIN_NDF" =~ ^[0-9]+$ ]] || die "--min-ndf must be a number"
[[ -z "$SIM_DIR" || "$MODE" == reco ]] || die "--sim-dir is for --mode reco"
[[ "$KEEP_TRUTH" == 0 || "$MODE" == reco ]] || die "--keep-truth is for --mode reco"
[[ -z "$SEED_RMAX" || "$SEED_RMAX" == 360 || "$SEED_RMAX" == 560 ]] || die "--seed-rmax must be 360 or 560"
[[ -z "$CKF_INIT" || "$CKF_INIT" =~ ^((relp|ang|phi|lam)[0-9]*\.?[0-9]+)(_((relp|ang|phi|lam)[0-9]*\.?[0-9]+))*$ ]] \
  || die "--ckf-init must look like relp1, ang0.3 or relp1_ang0.3"
[[ -z "$CKF_INIT" || "$MODE" == reco ]] || die "--ckf-init is for --mode reco"
[[ "$OUTER" == 0 || "$MODE" == reco ]] || die "--outer-pass is for --mode reco"

mts_load_site
[[ -n "$OVERLAY_OPT" ]] && OVERLAY="$OVERLAY_OPT"
[[ "$OVERLAY" == none || "$OVERLAY" == full || "$OVERLAY" == trimmed ]] \
  || die "--overlay must be none, full or trimmed (got '$OVERLAY')"
if [[ "$OVERLAY" != none ]]; then
  [[ "$MODE" == reco ]] || die "--overlay is for --mode reco"
  [[ "$NEVT" == 1 ]] || die "--overlay $OVERLAY needs --nevt 1: every BIB event is used for one signal event and files are not reused, so the run stops after the first event"
  if [[ "$OVERLAY" == full ]]; then
    BIB_DIR="$BIB_SIM_DIR"; BIB_FILES=(iPairs.slcio mum_{0..5}.slcio mup_{0..5}.slcio)
  else
    BIB_DIR="$BIB_TRIM_DIR"; BIB_FILES=(BIB_10T_MuSICV2_Trim{Minus,Plus}_0{0,1}.slcio BIB_10T_MuSICV2_TrimiPairs.slcio)
  fi
  [[ -n "$BIB_DIR" ]] || die "--overlay $OVERLAY: BIB_$([[ "$OVERLAY" == full ]] && echo SIM || echo TRIM)_DIR is not set for site $MTS_SITE"
  for f in "${BIB_FILES[@]}"; do [[ -s "$BIB_DIR/$f" ]] || die "BIB file missing or empty: $BIB_DIR/$f"; done
fi
mts_check_sample "$SAMPLE" "$MASS"
Q="${SAMPLE%%_*}"
SUFFIX="$(printf '%05d' "$((10#$INDEX))")"
STEM="${Q}_${MASS}_${SUFFIX}"
mts_sample_dirs "$SAMPLE" "$MASS"
BIN="$SAMPLE_DIR"
if [[ -n "$MIN_NDF" ]]; then
  RECO_SUBDIR+="_minndf${MIN_NDF}"; TUPLE_SUBDIR+="_minndf${MIN_NDF}"
fi
if [[ -n "$SEED_RMAX" ]]; then
  RECO_SUBDIR+="_seedr${SEED_RMAX}"; TUPLE_SUBDIR+="_seedr${SEED_RMAX}"
fi
if [[ -n "$CKF_INIT" ]]; then
  RECO_SUBDIR+="_ckf${CKF_INIT}"; TUPLE_SUBDIR+="_ckf${CKF_INIT}"
fi
if [[ "$OUTER" == 1 ]]; then
  RECO_SUBDIR+="_outer"; TUPLE_SUBDIR+="_outer"
fi
if [[ "$OVERLAY" != none ]]; then
  BIB_SUFFIX="_bib"; [[ "$OVERLAY" == trimmed ]] && BIB_SUFFIX="_bibtrim"
  RECO_SUBDIR+="$BIB_SUFFIX"; TUPLE_SUBDIR+="$BIB_SUFFIX"
fi
if [[ "$KEEP_TRUTH" == 1 ]]; then
  RECO_SUBDIR+="_truth"; TUPLE_SUBDIR+="_truth"
fi

OUT_TUPLE="$OUT_ROOT/$BIN/$TUPLE_SUBDIR/tuples_${STEM}.root"
if [[ "$MODE" == reco ]]; then
  STEER_FILE=reco_steer_jets.py
  INPUT="${SIM_DIR:-$DATA_ROOT/$BIN/sim}/sim_${STEM}.slcio"
  OUT_RECO="$OUT_ROOT/$BIN/$RECO_SUBDIR/reco_${STEM}.slcio"
else
  STEER_FILE=ntuple_only.py
  INPUT="$RECO_ROOT/$BIN/$RECO_SUBDIR/reco_${STEM}.slcio"
  OUT_RECO=""
fi

echo "========================================================================"
info "site $MTS_SITE | mode $MODE | $BIN | index $SUFFIX | nevt $NEVT | host $(hostname)"
[[ -n "$MIN_NDF" ]] && info "MinNdf : $MIN_NDF (FilterTrk_jets; default 17)"
[[ -n "$CKF_INIT" ]] && info "CKF    : starting uncertainties $CKF_INIT (CKFTrackingNoIl; default RelP 0.25, angles 1 deg)"
[[ "$OUTER" == 1 ]] && info "outer  : extra CKF pass seeded at 164/354/554 mm, ndf > 9, no vertex hit, merged into the jet tracks"
[[ "$OVERLAY" != none ]] && info "BIB    : $OVERLAY overlay from $BIB_DIR"
[[ -n "$SEED_RMAX" ]] && info "seeds  : vertex + inner-tracker layers inside $SEED_RMAX mm (CKFTrackingNoIl; default vertex only)"
info "input  : $INPUT"
info "ntuple : $OUT_TUPLE"
[[ -n "$OUT_RECO" ]] && info "reco   : $OUT_RECO"
echo "========================================================================"

# --- skip if already done ----------------------------------------------------
if [[ "$FORCE" != 1 ]] && mts_exists "$OUT_TUPLE" && { [[ -z "$OUT_RECO" ]] || mts_exists "$OUT_RECO"; }; then
  grn "[job] SKIP: outputs already exist (use --force to redo)"; exit 0
fi

[[ -f "$IMAGE" ]] || die "container image not found: $IMAGE"
[[ -f "$STEER_DIR/$STEER_FILE" ]] || die "steering file not found: $STEER_DIR/$STEER_FILE"
mts_check_library

# --- work directory ------------------------------------------------------------
WORK="$(mktemp -d "$SCRATCH_ROOT/mts_${STEM}_${MODE}_XXXXXX")"
cleanup() { if [[ "$KEEP_WORKDIR" == 1 ]]; then info "work dir kept: $WORK"; else rm -rf "$WORK"; fi; }
trap cleanup EXIT
ln -s "$STEER_DIR/conf" "$WORK/conf"      # steering uses sys.path 'conf' and conf/... paths
BIB_BINDS=()
if [[ "$OVERLAY" == full ]]; then
  BIB_BINDS=("$BIB_DIR:/MuSIC10TeV/BIB_SIM")   # BIB_PATH in conf/overlay.py
elif [[ "$OVERLAY" == trimmed ]]; then
  ln -s "$BIB_DIR" "$WORK/BIB_TRIM"           # BIBTRIM_PATH is relative: BIB_TRIM/
  BIB_BINDS=("$BIB_DIR")
fi

# --- stage input ---------------------------------------------------------------
if is_remote "$INPUT"; then
  info "staging input with $XRDCP"
  mts_fetch "$INPUT" "$WORK/input.slcio" || die "could not fetch $INPUT"
  IN_LOCAL="$WORK/input.slcio"
else
  [[ -f "$INPUT" ]] || die "input not found: $INPUT"
  IN_LOCAL="$INPUT"
fi

# --- run -----------------------------------------------------------------------
ARGS="--input '$IN_LOCAL' --tupleout '$WORK/tuples.root' --nevt $NEVT"
[[ "$MODE" == reco ]] && ARGS+=" --overlay $OVERLAY --output '$WORK/reco.slcio' --root '$WORK/aida'"
[[ "$MODE" == reco && -n "$MIN_NDF" ]] && ARGS+=" --min-ndf $MIN_NDF"
[[ "$KEEP_TRUTH" == 1 ]] && ARGS+=" --keep-truth"
[[ "$MODE" == reco && -n "$SEED_RMAX" ]] && ARGS+=" --seed-rmax $SEED_RMAX"
[[ "$MODE" == reco && -n "$CKF_INIT" ]] && ARGS+=" --ckf-init $CKF_INIT"
[[ "$MODE" == reco && "$OUTER" == 1 ]] && ARGS+=" --outer-pass"

START=$(date +%s)
set +e
mts_exec "$WORK" "$(dirname "$IN_LOCAL")" ${BIB_BINDS[@]+"${BIB_BINDS[@]}"} -- "
  cd '$WORK'
  export MARLIN_DLL=\$(echo \$MARLIN_DLL | sed 's|$CONTAINER_LCTUPLE|$LCTUPLE_LIB|')
  k4run '$STEER_DIR/$STEER_FILE' $ARGS
" > "$WORK/k4run.log" 2>&1
RC=$?
set -e
WALL=$(( $(date +%s) - START ))
info "k4run exit $RC, wall time ${WALL}s"

fail() {
  red "[job] FAILED: $*" >&2
  echo "----- last 40 lines of the k4run log -----" >&2; tail -40 "$WORK/k4run.log" >&2
  exit 1
}
[[ "$RC" == 0 ]] || fail "k4run exited with $RC"
grep -q "Loading library ${LCTUPLE_LIB}$" "$WORK/k4run.log" \
  || fail "the local LCTuple library was not loaded (MARLIN_DLL substitution failed)"
[[ -s "$WORK/tuples.root" ]] || fail "no ntuple written"
[[ "$MODE" == ntuple || -s "$WORK/reco.slcio" ]] || fail "no reco slcio written"

# --- validate the ntuple and stamp provenance ------------------------------------
cat > "$WORK/provenance.json" <<EOF
{"mode": "$MODE", "sample": "$SAMPLE", "mass": "$MASS", "index": "$SUFFIX", "nevt": $NEVT,
 "input": "$INPUT", "site": "$MTS_SITE", "host": "$(hostname)",
 "date": "$(date -u +%Y-%m-%dT%H:%M:%SZ)", "wall_s": $WALL,
 "repo_commit": "$(mts_git_desc "$MTS_REPO")",
 "lctuple_commit": "$(mts_bi lctuple_commit)", "lctuple_describe": "$(mts_bi lctuple_describe)",
 "lctuple_built_at": "$(mts_bi built_at)",
 "image": "$IMAGE", "image_sha256": "$(mts_bi image_sha256)", "overlay": "$OVERLAY", "bib_dir": "${BIB_DIR:-}",
 "min_ndf": ${MIN_NDF:-17}, "seed_rmax": ${SEED_RMAX:-150}, "ckf_init": "${CKF_INIT:-default}", "outer_pass": $([[ "$OUTER" == 1 ]] && echo true || echo false), "keep_truth": $([[ "$KEEP_TRUTH" == 1 ]] && echo true || echo false)}
EOF
cat > "$WORK/check.py" <<'EOF'
import json, sys, ROOT
ROOT.gErrorIgnoreLevel = ROOT.kError
path, prov = sys.argv[1], sys.argv[2]
f = ROOT.TFile.Open(path, "UPDATE")
if not f or f.IsZombie():
    sys.exit("cannot open ntuple")
n = {}
for name in ("JET_kt", "TrueJets"):
    t = f.Get(name)
    if not t or t.GetEntries() == 0:
        sys.exit(f"tree {name} missing or empty")
    n[name] = t.GetEntries()
if n["JET_kt"] != n["TrueJets"]:
    sys.exit(f"entry mismatch {n}")
if not f.Get("TrueJets").GetBranch("nmcp"):
    sys.exit("TrueJets has no nmcp branch")
text = json.dumps(dict(json.load(open(prov)), entries=n["TrueJets"]))
f.cd(); ROOT.TNamed("mts_provenance", text).Write("", ROOT.TObject.kOverwrite); f.Close()
print(f"OK entries={n['TrueJets']}")
EOF
CHECK="$(mts_exec "$WORK" -- "python3 '$WORK/check.py' '$WORK/tuples.root' '$WORK/provenance.json'" 2>&1 | tail -1)" || true
[[ "$CHECK" == OK* ]] || fail "ntuple validation: $CHECK"
info "ntuple check: $CHECK"

# --- publish -------------------------------------------------------------------------
if [[ -n "$OUT_RECO" ]]; then
  mts_publish "$WORK/reco.slcio" "$OUT_RECO" || fail "could not publish $OUT_RECO"
fi
mts_publish "$WORK/tuples.root" "$OUT_TUPLE" || fail "could not publish $OUT_TUPLE"
grn "[job] SUCCESS $BIN $SUFFIX ($MODE, ${CHECK#OK }, ${WALL}s)"
