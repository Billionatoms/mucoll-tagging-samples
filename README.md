# mucoll-tagging-samples

Production of MuSIC 10 TeV flavour-tagging samples (bb, cc, qq dijets) for Muon Collider
b-tagging studies, using the `MuonC_MuSICv2_v5_dev` apptainer container.

## Components

| Path | What | Version |
|---|---|---|
| `LCTuple/` | Submodule: fork of [MuonColliderSoft/LCTuple](https://github.com/MuonColliderSoft/LCTuple), branch `music10Tev-fixes` | based on tag `MuSICv2-pre04` (045bccc) |
| `Jet-tagging/` | Reconstruction and ntuple steering, imported from [MuonColliderSoft/Jet-tagging](https://github.com/MuonColliderSoft/Jet-tagging) | upstream `main` at 03741b9 |
| `sim_steering/` | The ddsim steering that simulated the samples, extracted from a sim file's run header | see `sim_steering/README.md` |

**Known limitation of the reco steering: stiff tracks are lost.** The tracking settings are the upstream
defaults, the same as for the official VBF training samples, and they keep reco jets at about half the
truth-jet energy in these 10 TeV samples:

- `FilterTrk` (`reco_steer_jets.py`) and `FilterTracksCone` (`conf/tracking.py`) leave `MaxPt` at the
  `FilterTracks` default of 1000 GeV (`music10Tev` branch of MarlinTrkProcessors, commit `692194c7`),
  which removes every track above 1 TeV $p_T$.
- `CKF_Chi2CutOff` stays at 10. At 10, tracks of a few hundred GeV and up lose their tracker hits after
  the vertex detector and are then removed by `MinNdf`.

Lifting `MaxPt` and raising the cut-off to 100 was tried on 10 Nov 2026 (commit `70023c4`): on 100
full-sim tc events the charged jet energy went from 0.48 to 0.73 of truth and the jet response from 0.51
to 0.65. It was undone on 13 Nov 2026, as agreed in the supervisor meeting that day: above 1 TeV, with
the beam-induced background in the event, fake tracks far outnumber real ones, and the cut was tuned with
the detector full of BIB hits, which signal-only simulation does not show. Any change has to be agreed
with the people who tune the MuSIC tracking. The calorimeter calibration was not changed either: with the
HCAL outside the solenoid, Pandora's default clustering and track-cluster association cuts cannot span
the coil gap, so a charged hadron's HCAL shower is left as a neutral hadron and a correct hadronic scale
would double count. Anything reconstructed with commit `70023c4` in place used the changed tracking and
does not match the other samples.

**MC particles in the ntuple: the cap is 3000, not the LCTuple default of 1000.** LCTuple stores the
first `MCParticleMaxParticles` entries of `MCParticle`, generator particles first and Geant4 secondaries
after them. The 10 TeV s-channel and tc events have larger generator records than the VBF samples:
over 10,000 events of the first gen file, the median is 590 to 620 particles, 8.5 to 9.3% of the events
have more than 1000 and the largest has 2308 (cc). With a cap of 1000, about 2.6% of the stable charged
particles from $b$-hadron decays in bb events were cut from the ntuple. Since 16 Nov 2026 the cap is
3000 on `TrueJets`, the tree that holds the MC block, in both `conf/ntuple.py` (used by the reco) and
`ntuple_only.py`, and on the unused `MyLCTuple`. Only the stored MC block changes: on 100 tc events
the first 1000 MC entries and every other readable branch are identical to the 1000 cap,
and the files grow from about 1.4 to 3.6 MB per 25 events. The reco files keep `MCParticle`, so older
ntuples are brought up to date with `--mode ntuple`, without rerunning the reco. The VBF training ntuples
(`ntuple_v2`) were made with the cap at 1000; there it truncates only `m1000_5000` (29 to 88 events in
100k, see `validation/README.md`).

The container ships a precompiled LCTuple from the `music10Tev` branch (around tag `MuSICv2-pre03`).
The fork fixes bugs in that branch; the rebuilt library replaces the container one at run time
via `MARLIN_DLL`.

## Software base

- Containers: `/eos/experiment/muoncollider/software/MuonC_MuSICv2_v5.sif` and `MuonC_MuSICv2_v5_dev.sif`,
  based on iLCSoft `v02-09-MC` plus customised processors (see the MuSIC samples [CodiMD](https://codimd.web.cern.ch/IsLF65wBQ3iSvkYg3TDoQQ)).
- Official samples: `/eos/experiment/muoncollider/data/EUS/samples/MuSIC_v2/JETtagging`.

## Clone

    git clone --recurse-submodules https://github.com/Billionatoms/mucoll-tagging-samples.git

## Usage

Pick a site with `MTS_SITE` (`local`, `artemis`, `lxplus`; see `config/sites/`).
Personal path overrides go in `config/site.local.env` (git-ignored).

1. Build the patched LCTuple inside the container (once per site, and after every submodule bump):

       MTS_SITE=artemis scripts/build_lctuple.sh

2. Run one file locally, or test a site:

       MTS_SITE=local scripts/run_job.sh bb_dijet m0_100 0 --mode ntuple
       MTS_SITE=local scripts/run_job.sh bb_dijet m0_100 0 --mode reco --nevt 3

3. Submit whole bins:

       batch/slurm/submit.sh all all --mode reco                  # Artemis
       batch/htcondor/submit.sh bb_dijet m1000_5000 --mode ntuple # lxplus

   Add `--dry-run` to see what would be submitted, and start with `--range 0-4`.

`--mode reco` runs sim -> reco + ntuple; `--mode ntuple` reruns only LCTuple on existing reco files.
Jobs refuse to run if the LCTuple build does not match the pinned submodule commit, skip files
whose outputs already exist (`--force` to redo), validate the ntuple before publishing it, and stamp
it with a `mts_provenance` TNamed (repo and LCTuple commits, image hash, input, date).

**Looser jet-track filter (`--min-ndf N`).** `FilterTrk_jets`, the track filter before Pandora,
keeps tracks with ndf > `MinNdf`; the default 17 means ndf >= 18, about 9 hits. `run_job.sh` and
`batch/slurm/submit.sh` take `--min-ndf N` to change it for a study, and write to `reco_minndfN/`
and `ntuples_minndfN/` next to the nominal folders, so nominal files are never overwritten. The
value is recorded as `min_ndf` in the ntuple's `mts_provenance`. `--sim-dir DIR` reads the sim
files from another folder, e.g. the copies on /research:

    batch/slurm/submit.sh bb_schannel incl --range 0-39 --min-ndf 15 \
        --sim-dir /research/futurecollider/muoncollider/mucoll_samples/MuSIC_v2_10TeV_samples/s-channel_samples/bb_dijets/sim

**Truth-linked reco (`--keep-truth`).** For tracking studies, `run_job.sh` and `batch/slurm/submit.sh`
take `--keep-truth`, which keeps the `SimTrackerHit` collections and the CKF seeds (`SeedTracks`) that
the reco otherwise drops. With them the `<Subsystem>_rel` relations lead from every digitised hit to
its `MCParticle`. The outputs go to `reco[_minndfN]_truth/` and `ntuples[_minndfN]_truth/`; a
5-event s-channel $b\bar{b}$ file is 7.8 MB. `SeedTracks` hold only the seed parameters, no hits; each
seed gives one `AllTracks` candidate, which keeps the seed's hits.

**Seed-layer pilot (`--seed-rmax 360|560`).** The first CKF pass (`CKFTrackingNoIl`) seeds only from
the vertex layers at 40–101 mm (`SeedFinding_RMax` 150), so a particle born beyond about 100 mm gets
no track. `--seed-rmax R` adds the inner-tracker barrel layers inside R to the seeding layers and keeps
the vertex ones: 164 and 354 mm for 360 (ACTS 17:2, 17:4), and also 554 mm for 560 (20:2). The doublet
windows, the phi bin width (`DeltaRMax`), `DeltaRMinTop` and, for 560, `ZMax` move with it; the values
and the reasons are in `reco_steer_jets.py`. `CollisionRegion`, `ImpactMax`, `MinPt` and the filter
before Pandora are unchanged, so tracks seeded only outside the vertex detector are still dropped
there (no vertex hit, too few hits for ndf > 17); look for them in `AllTracks` and `SiTracks`.

The phi neighbourhood of the seed search is widened too (`SeedFinding_phiTopBinLen`/`BottomBinLen` 5 for
360, 13 for 560). The processor converts the seeding grid's `MinPt` to internal units twice, so ACTS
sizes the phi bins as if `MinPt` were 500 GeV and their width shrinks as `RMax` grows (274 bins
nominal, 587 at 360, 1781 at 560). With the default ±1 bin, prompt tracks below about 3 GeV then lost
every seed; the widened search covers at least the nominal window. Use the option with
`--keep-truth`; the outputs go to `reco_seedrR_truth/` and `ntuples_seedrR_truth/`:

    batch/slurm/submit.sh bb_schannel incl --range 0-39 --seed-rmax 560 --keep-truth \
        --sim-dir /research/futurecollider/muoncollider/mucoll_samples/MuSIC_v2_10TeV_samples/s-channel_samples/bb_dijets/sim

**CKF starting-uncertainty scan (`--ckf-init SPEC`).** Above 100 GeV most seeded tracks that fail
`FilterTrk_jets` (ndf > 17) come out of the CKF short. The CKF starts each seed with a diagonal
covariance (`InitialTrackError_RelP` 0.25 relative in q/p, `_Phi` and `_Lambda` 1°, `_Pos` 10 µm, the
processor defaults). `--ckf-init` changes them for `CKFTrackingNoIl` only (the jet tracks). SPEC joins
`relp<X>`, `ang<deg>` (both angles), `phi<deg>` and `lam<deg>` with `_`, e.g. `relp1`, `ang0.3` or
`relp1_ang0.3`. Outputs go to `reco_ckfSPEC[_truth]/` and the value is recorded as `ckf_init` in the
provenance:

    batch/slurm/submit.sh tc_signal incl --range 0-11 --ckf-init relp1 --keep-truth

**Outer pass (`--outer-pass`).** The seed-layer pilot finds candidates for $b$- and $c$-decay
daughters born beyond 73 mm, but `FilterTrk_jets` drops them: they have no vertex-detector hit and
a median of 6 hits. `--outer-pass` adds a second CKF pass (`CKFTrackingOuter`) seeded only from the
inner-tracker barrel layers at 164, 354 and 554 mm, with the seed windows of `--seed-rmax 560`. The
CKF does not propagate backwards, so these tracks carry no vertex hit. They get their own filter
(`FilterTrk_outer`: no vertex-hit requirement, ndf > 9, i.e. at least 5 measurements, the other
cuts as in `FilterTrk_jets`). They are then merged with the nominal jet tracks
(`SiTracks_Filtered_main`), and a duplicate removal writes `SiTracks_Filtered`, which Refit and
Pandora read, so a particle found by both passes keeps one track. The main pass and its filter
are unchanged, and the option can be combined with the others. The reasons for ndf > 9 are in
`reco_steer_jets.py`. Outputs go to `reco[...]_outer[_truth]/`, and the provenance records
`outer_pass`:

    batch/slurm/submit.sh tc_signal incl --range 0-39 --outer-pass --keep-truth

**BIB overlay (`--overlay full|trimmed`, 5 Dec 2026).** By default the reco runs without beam-induced
background (`OVERLAY=none`). `run_job.sh` and `batch/slurm/submit.sh` take `--overlay` with the two BIB
sets of the MuSIC_v2 production, both copied from `/eos/experiment/muoncollider/data/EUS/`:

- `full` (`OverlayBIB`): `sim_MusicV2/`, i.e. `mum_0`–`5`, `mup_0`–`5` (1,111 events each) and
  `iPairs` (1 event), 73 GB. The steering reads it from `/MuSIC10TeV/BIB_SIM/`, so the job mounts
  `$BIB_SIM_DIR` there.
- `trimmed` (`OverlayTrimmed`, the steering's own default): `trim_MusicV2/`, i.e. `TrimMinus_00/01`,
  `TrimPlus_00/01` and `TrimiPairs` (one pre-merged, time-trimmed event each). The steering reads them from
  the relative path `BIB_TRIM/`, so the job links `$BIB_TRIM_DIR` into its work directory under that name.
  The files carry the detector name `MuColl_v1_10TeV_vxd`, but their hits sit on the MuSIC_v2 layer radii
  (vertex 30–102 mm, inner tracker 164–557 mm, outer tracker 817–1493 mm, checked on `TrimMinus_00`
  against `mum_0` on 5 Dec 2026), so the name is a leftover of the trimming job.

The folders are `BIB_SIM_DIR` and `BIB_TRIM_DIR` in the site config (set for Artemis). Each signal event
takes every BIB event of the set (`NumberBackground` 13,333 or 5), and `AllowReusingBackgroundFiles` is
false, so `OverlayTimingGeneric` stops the run after the first signal event. Jobs with an overlay therefore
process one event (`--nevt 1`; the submitter sets it), one job per file. Outputs go to `reco[...]_bib/`
(full) or `reco[...]_bibtrim/` (trimmed), after `_outer` and before `_truth`; the provenance records
`overlay` and `bib_dir`. The submitter asks for the `long` partition (Artemis's default `general` stops jobs at 8 h), 2 days, 4 CPUs and 128 GB per job, a first guess for the
pilot rather than a measurement. Pass `SBATCH_EXTRA="--mem=64G"` to change it, and check the peak with
`sacct -j <job> -o JobID,MaxRSS,Elapsed`. Nominal and outer pass, 5 tc events with the full BIB:

    batch/slurm/submit.sh tc_signal incl --range 0-4 --overlay full --keep-truth
    batch/slurm/submit.sh tc_signal incl --range 0-4 --overlay full --keep-truth --outer-pass

**Truth links (always on, from 3 Dec 2026).** After the PFO selection, MarlinReco's `RecoMCTruthLinker`
runs as in the MuColl SoftCheck steering (`muonc-base-installation/SoftCheck/confile/Monitoring.xml` in the
image). It writes two persistent relations to the reco file, with or without `--keep-truth`:

- `SiTracksMCTruthLink` (Track -> MCParticle) for every `SiTracks_Refitted` track: the hits are followed
  through the digitiser relations to the `MCParticle`s that made them, one entry per contributing particle,
  weight = its fraction of the track's hits.
- `RecoMCTruthLink` (PFO -> MCParticle) for every `SelectedPandoraPFOs` entry (SoftCheck uses all
  `PandoraPFOs`): charged PFOs get the top hit owner of their track (weight = its hit fraction), neutral PFOs
  the main contributor to the cluster energy.

The `JET_kt` ntuple stores `RecoMCTruthLink` with LCTuple's stock relation branches (prefix `r2m`): `r2mf` is
the PFO's row in the `rc` block, `r2mt` the particle's index in the `MCParticle` collection (the order of the
`TrueJets` MC block; it can exceed `nmcp` when the block is capped at 3,000), `r2mw` the weight. A jet
daughter is found in the `rc` block by its four-momentum (`daughters_PX/PY/PZ/E` equal `rcmox/rcmoy/rcmoz/rcene`
exactly; LCTuple's own daughter index `jrcidx` is only written together with the LCFIPlus tag branches, which
these jets do not have). `TrueJets` now runs before `JET_kt`, because LCTuple sets the `MCParticle` indices in
the instance that writes the MC block.

Nothing in the reconstruction reads the relations (LCFIPlus names `RecoMCTruthLink` as `MCPFORelation`, but
its PFOs are `PFOfromTracks_cone`). On 5 tc events every readable `JET_kt` and `TrueJets` branch (99 and 84)
is identical to the reco without them, and the charged jet daughters (220) get the same particle and weight
as a separate hit count. Reco made before this change has no relation, so `r2mnrel` is 0 (`ntuple_only.py`
writes the branches when the relation is there). No LCTuple rebuild is needed: the processor comes with the
image.

Checks for the outputs (generator record truncation, stale values, file-to-file comparison) are in
`validation/`, see `validation/README.md`.

## New samples

The s-channel dijets (`bb_schannel`, `cc_schannel`, `qq_schannel`) and the $\mu^+\mu^- \to tc$
signal (`tc_signal`) are generated and simulated here, then go through the same reco and ntuple
chain with mass bin `incl`. See `generation/README.md`.

### From generator files to reco and ntuples in one job

`scripts/run_chain.sh` runs sim -> reco -> ntuple for one chunk of 25 generated events and keeps
only the reco and ntuple files: a 25-event sim file is 6-7 GB, the reco and ntuple about 0.1 GB.
It calls the two existing steps unchanged, `scripts/run_sim.sh` and `scripts/run_job.sh --mode reco`,
with the sim file in a temporary folder between them, and deletes the sim file once the reco and
ntuple are published. The sim provenance (seeds, input file and checksum) is kept as
`reco/sim_<q>_incl_NNNNN.json`. If the reco fails, the sim file stays and a rerun starts from the
reco. Chunk `i` is events `25*(i mod 400)` to `25*(i mod 400)+24` of generator file `i / 400`.

    MTS_SITE=local scripts/run_chain.sh tc_signal 0 --nevt 1 --gen-dir <folder with gen_tc_incl_0000.*>
    batch/slurm/submit_chain.sh tc_signal --range 0-399 --dry-run      # Artemis, generator file 0
    batch/slurm/submit_chain.sh bb_schannel --range 0-39 \
        --gen-dir /research/futurecollider/muoncollider/mucoll_samples/MuSIC_v2_10TeV_samples/s-channel_samples/bb_dijets/gen

The generator files are read from the site's `GEN_ROOT/<sample dir>/gen/`, or from `--gen-dir`.
On Artemis the submitter puts the work directories (`SCRATCH_ROOT`) and the sim file between the
steps (`CHAIN_TMP`) on Lustre, because a chunk needs room for two copies of its sim file while it
runs. Each task asks for 4 CPU, 16 GB and 8 h; time a few chunks before submitting thousands. If
`config/site.local.env` sets `DATA_ROOT`, `GEN_ROOT`, `OUT_ROOT` or `BINDS`, write it as
`VAR="${VAR:-...}"` so the chain can point them elsewhere.

`--outer-pass` and `--keep-truth` (on `run_chain.sh` and `submit_chain.sh`) are passed to the reco
step and choose the output folders the way `run_job.sh` does: `reco_outer/` and `ntuples_outer/`,
`reco[_outer]_truth/`, with the sim provenance json next to the reco file. The skip check looks in
those folders too, so a chain chunk never lands in, or is skipped because of, the nominal `reco/`.
The chain always simulates its chunk; for files whose sim already exists use
`batch/slurm/submit.sh ... --outer-pass` instead:

    batch/slurm/submit_chain.sh qq_schannel --range 1200-1239 --outer-pass --dry-run

## Licence

GPL-3.0, matching LCTuple.

`Jet-tagging/` is imported from MuonColliderSoft/Jet-tagging (no upstream licence at the time of import); credit belongs to its original authors.
