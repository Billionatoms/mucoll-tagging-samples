import os
from Gaudi.Configuration import *

from Configurables import LcioEvent, EventDataSvc, MarlinProcessorWrapper
from k4FWCore.parseArgs import parser

##### Import processors
import sys
sys.path.append('conf')

from digit    import *
from overlay  import *
from tracking import *
from calo     import *
from ntuple   import *
from vertex   import *

### Some predefined variables
GEOFILE      = os.environ.get("MUCOLL_GEO", "")

### Arguments:
# --geo: geometry, default $MUCOLL_GEO
# --overlay: overlay type: ['full', 'trimmed', 'test', 'none'], default: trimmed
# --root: Root filename for AIDA processor, default: aida
# --output: slcio output file, default: Output.slcio
# --nevt: Number of event to process, default all
# --input: signal input file. REQUIRED.

parser.add_argument(
    "--geo",
    help="Compact detector description file",
    type=str,
    default = GEOFILE,
)

parser.add_argument(
    "--overlay",
    help="Which BIB overlay",
    type=str,
    choices=['full', 'trimmed', 'test', 'none'],
    default="trimmed",
)

parser.add_argument(
    "--input",
    help="Signal input file",
    type=str,
    required=True,
)

parser.add_argument(
    "--root",
    help="AIDA output root file",
    type=str,
    default="aida",
)

parser.add_argument(
    "--output",
    help="slcio output file",
    type=str,
    default="Output.slcio"
)

parser.add_argument(
    "--nevt",
    help="Number of events",
    type=int,
    default=-1,
)

parser.add_argument(
    "--tupleout",
    help="ROOT ntuple output file for JetAnalyzer",
    type=str,
    default="tuples.root",
)

# FilterTracks applies MinNdf as a strict inequality (ndf > MinNdf). The upstream
# value 17 means ndf >= 18, about 9 hits at 2 per hit. Lower values are for the
# looser-track studies only (30 Nov 2026 meeting: ndf >= 16 or >= 14, no lower).
parser.add_argument(
    "--min-ndf",
    help="MinNdf of FilterTrk_jets, the track filter before Pandora (default 17)",
    type=int,
    default=17,
)

# Truth-linked output for tracking studies only: keep the SimTrackerHits (so the
# digitised-hit relations *_rel can be followed to the MCParticles) and the CKF seeds
# (SeedTracks). Both are dropped by default; the files grow accordingly.
parser.add_argument(
    "--keep-truth",
    help="keep SimTrackerHit collections and SeedTracks in the output slcio",
    action="store_true",
)

# Seed-layer pilot (2 Dec 2026 meeting): let the first CKF pass seed also from the
# inner-tracker barrel layers inside 360 or 560 mm, keeping the vertex layers. Only
# the seeding changes; the filter before Pandora stays as it is. Default: vertex only.
parser.add_argument(
    "--seed-rmax",
    help="seed-layer pilot: CKFTrackingNoIl also seeds from the IT barrel layers inside "
         "360 or 560 mm (default: vertex layers only, RMax 150)",
    type=int,
    choices=[360, 560],
    default=None,
)

# CKF starting-uncertainty scan (3 Dec 2026, high-pT track loss study): above 100 GeV most
# seeded tracks that fail FilterTrk_jets are short (8 or fewer hits), carry foreign hits
# and miss their own outer hits by millimetres. The CKF starts each seed with a diagonal
# covariance: InitialTrackError_RelP 0.25 (relative q/p), _Phi and _Lambda 1 degree,
# _Pos 10 um (processor defaults, not set in conf/tracking.py). The scan varies them for
# CKFTrackingNoIl only (the jet tracks): larger RelP tests the poorly measured seed
# momentum, smaller angles test whether the wide window lets foreign hits win.
# SPEC: tokens joined by "_": relp<X> (relative q/p), ang<deg> (phi and lambda),
# phi<deg>, lam<deg>; e.g. relp1, ang0.3, relp1_ang0.3. Default: processor defaults.
parser.add_argument(
    "--ckf-init",
    help="CKFTrackingNoIl starting uncertainties, e.g. relp1, ang0.3, relp1_ang0.3 "
         "(default: RelP 0.25, phi and lambda 1 degree)",
    type=str,
    default=None,
)

# Outer pass (3 Dec 2026, after the seed-layer pilot): a second CKF pass seeded only from
# the inner-tracker barrel layers (164, 354, 554 mm), with its own filter, merged into the
# jet tracks before Refit. Its tracks have no vertex-detector hit (the CKF propagates
# outwards only), so FilterTrk_jets (vertex hit required, ndf > 17) would drop them all.
# Default: off, the jet tracks are those of CKFTrackingNoIl and FilterTrk_jets alone.
parser.add_argument(
    "--outer-pass",
    help="add a CKF pass seeded from the IT barrel layers (164/354/554 mm), filtered with "
         "ndf > 9 and no vertex-hit requirement, merged into the jet tracks",
    action="store_true",
)

the_args = parser.parse_known_args()[0]

algList = []
evtsvc = EventDataSvc()

read = LcioEvent()
read.OutputLevel = INFO
read.Files = [ the_args.input ]
algList.append(read)

########## Processor

DD4hep = MarlinProcessorWrapper("DD4hep")
DD4hep.OutputLevel = INFO
DD4hep.ProcessorType = "InitializeDD4hep"
DD4hep.Parameters = {
    "DD4hepXMLFile": [the_args.geo],
    "EncodingStringParameterName": ["GlobalTrackerReadoutID"]
}

Config = MarlinProcessorWrapper("Config")
Config.OutputLevel = INFO
Config.ProcessorType = "CLICRecoConfig"
Config.Parameters = {
    "VertexUnconstrained": ["OFF"],
    "VertexUnconstrainedChoices": ["ON", "OFF"]
}

AIDA = MarlinProcessorWrapper("AIDA")
AIDA.OutputLevel = INFO
AIDA.ProcessorType = "AIDAProcessor"
AIDA.Parameters = {
    "Compress": ["1"],
    "FileName": [ the_args.root ],
    "FileType": ["root"]
}

EventNumber = MarlinProcessorWrapper("EventNumber")
EventNumber.OutputLevel = INFO
EventNumber.ProcessorType = "Statusmonitor"
EventNumber.Parameters = {
    "HowOften": ["1"]
}


LCIOWriter_all = MarlinProcessorWrapper("LCIOWriter_all")
LCIOWriter_all.OutputLevel = INFO
LCIOWriter_all.ProcessorType = "LCIOOutputProcessor"
LCIOWriter_all.Parameters = {
    "DropCollectionNames": [ "SeedTracks" ],
    "DropCollectionTypes": ['SimCalorimeterHit','SimTrackerHit'],
    "FullSubsetCollections": [],
    "KeepCollectionNames": [],
    "LCIOOutputFile": [ the_args.output ],
    "LCIOWriteMode": ["WRITE_NEW"]
}
if the_args.keep_truth:
    LCIOWriter_all.Parameters["DropCollectionNames"] = []
    LCIOWriter_all.Parameters["DropCollectionTypes"] = ['SimCalorimeterHit']

# CKFTrackingNoIl as defined in conf/tracking.py, before --seed-rmax or --ckf-init touch it;
# the outer pass (--outer-pass) starts from these.
CKF_NOIL_DEFAULT = {k: list(v) for k, v in CKFTrackingNoIl.Parameters.items()}

# Seed-layer pilot (--seed-rmax). ACTS ids and radii are those the image's ACTSTracking
# builds for MuSIC_v2: IT barrel 164 mm = volume 17 layer 2, 354 mm = 17:4 (both
# |z| <= 481.6 mm), 554 mm = 20:2 (its own volume, |z| <= 692.3 mm). Sensor radii
# reach 167.2, 356.8 and 556.7 mm (staggered modules). What else has to move with RMax:
#  - DeltaRMaxTop/Bottom are the real doublet windows. 101/164/354 seeds need a top
#    window of 193 mm (bottom 66, already inside 80); 164/354/554 need top 203 and
#    bottom 193.
#  - DeltaRMax is not a doublet cut; it only enters the grid binning. Set to the top
#    window.
#  - DeltaRMinTop 2 -> 5: the IT modules are staggered by 2.5 mm, so with 2 two hits
#    on overlapping modules of one layer can form a top doublet. The vertex barrel
#    layers are at least 8.5 mm apart in r, so their doublets are not affected.
#  - phiTopBinLen/phiBottomBinLen 1 -> 5 (360) or 13 (560). The processor converts the
#    grid's minPt to internal units twice (gridCfg.minPt = finderCfg.minPt after
#    finderCfg.toInternalUnits(), then gridCfg.toInternalUnits()), so ACTS sizes the
#    phi bins as if MinPt were 500 GeV and the width comes from the ImpactMax term,
#    asin(3/(RMax-DeltaRMax)) - asin(3/RMax): 274 bins (0.0229 rad) nominal, 587 at
#    360, 1781 at 560. With +-1 bin the larger RMax would cut the phi window below the
#    nominal one and prompt 0.6-3 GeV tracks lose all seeds. The values reach at least
#    the nominal +-1 window at its widest, 2 x 0.0229 rad (4.3 bins at 360, 13.0 at
#    560). Checked on 10 tc events with a standalone copy of the processor's seeding
#    (it reproduces the reco's seed counts): no particle seeded in the nominal reco
#    loses its seed (+-4 is the smallest such value at 360, +-13 at 560).
#    Full reco, same 10 events, particles owning a SiTracks_Filtered track: nominal 583,
#    360 -> 623 (43 gained, 3 lost), 560 -> 625 (46 gained, 4 lost). The lost ones keep
#    their seeds but lose later: duplicate removal breaks a tie in hits by the lower
#    chi2 and keeps a variant with outliers that fails ndf > 17, or the 2-seeds-per-
#    middle-hit cap picks another seed and the CKF builds only a shorter track.
#  - ZMax 500 -> 700 for 560 only: the 554 mm layer reaches |z| = 692.3 mm.
#  - RMax at MinPt 500 MeV and 5 T must stay <= 667 mm, or the ACTS grid throws.
# CollisionRegion (3.5), ImpactMax (3), MinPt (500) and the IT endcaps stay out of
# this pilot: with 3.5 mm only outer seeds above a few GeV pass the z-origin cut.
SEED_PILOT = {
    360: {"layers": ["17", "2", "17", "4"],
          "SeedFinding_RMax": "360", "SeedFinding_DeltaRMax": "200",
          "SeedFinding_DeltaRMaxTop": "200", "SeedFinding_DeltaRMaxBottom": "80",
          "SeedFinding_DeltaRMinTop": "5", "SeedFinding_ZMax": "500",
          "SeedFinding_phiTopBinLen": "5", "SeedFinding_phiBottomBinLen": "5"},
    560: {"layers": ["17", "2", "17", "4", "20", "2"],
          "SeedFinding_RMax": "560", "SeedFinding_DeltaRMax": "210",
          "SeedFinding_DeltaRMaxTop": "210", "SeedFinding_DeltaRMaxBottom": "200",
          "SeedFinding_DeltaRMinTop": "5", "SeedFinding_ZMax": "700",
          "SeedFinding_phiTopBinLen": "13", "SeedFinding_phiBottomBinLen": "13"},
}
if the_args.seed_rmax is not None:
    pilot = SEED_PILOT[the_args.seed_rmax]
    CKFTrackingNoIl.Parameters["SeedingLayers"] = (
        list(CKFTrackingNoIl.Parameters["SeedingLayers"]) + pilot["layers"])
    for key, value in pilot.items():
        if key != "layers":
            CKFTrackingNoIl.Parameters[key] = [value]
    print(f"[seed pilot] CKFTrackingNoIl seeds inside {the_args.seed_rmax} mm: "
          + ", ".join(f"{k}={CKFTrackingNoIl.Parameters[k]}" for k in
                      ["SeedingLayers"] + [k for k in pilot if k != "layers"]))

if the_args.ckf_init is not None:
    import math
    import re
    ckf_init = {}
    for token in the_args.ckf_init.split("_"):
        m = re.fullmatch(r"(relp|ang|phi|lam)([0-9]*\.?[0-9]+)", token)
        if not m:
            raise ValueError(f"--ckf-init: bad token '{token}' (use relp<X>, ang<deg>, phi<deg>, lam<deg>)")
        key, value = m.group(1), float(m.group(2))
        if value <= 0:
            raise ValueError(f"--ckf-init: '{token}' must be positive")
        if key == "relp":
            ckf_init["InitialTrackError_RelP"] = value
        if key in ("ang", "phi"):
            ckf_init["InitialTrackError_Phi"] = math.radians(value)
        if key in ("ang", "lam"):
            ckf_init["InitialTrackError_Lambda"] = math.radians(value)
    for key, value in ckf_init.items():
        CKFTrackingNoIl.Parameters[key] = [f"{value:.8g}"]
    print(f"[ckf init] CKFTrackingNoIl {the_args.ckf_init}: "
          + ", ".join(f"{k}={CKFTrackingNoIl.Parameters[k]}" for k in ckf_init))

#### reduced version
LCIOWriter_light = MarlinProcessorWrapper("LCIOWriter_light")
LCIOWriter_light.OutputLevel = INFO
LCIOWriter_light.ProcessorType = "LCIOOutputProcessor"
LCIOWriter_light.Parameters = {
    "DropCollectionNames": [ "SeedTracks", "AllTracks", 'SiTracks' ],
    "DropCollectionTypes": ['SimCalorimeterHit','SimTrackerHit', 'TrackerHitPlane', 'LCRelation', 'MCParticle'],
    "FullSubsetCollections": ['CaloHits_rel', 'MuonHits_rel'],
    "KeepCollectionNames": [],
    "LCIOOutputFile": [ the_args.output ],
    "LCIOWriteMode": ["WRITE_NEW"]
}



Refit.Parameters["InputTrackCollectionName"] = [ TRK_FILTER ]

# Truth links (MarlinReco RecoMCTruthLinker, configured as in the MuColl SoftCheck steering,
# muonc-base-installation/SoftCheck/confile/Monitoring.xml). For every SiTracks_Refitted track it
# follows the hits through the TrackerHit -> SimTrackerHit relations to the MCParticles that made
# them: SiTracksMCTruthLink, weight = each particle's fraction of the track's hits. RecoMCTruthLink
# links every SelectedPandoraPFO (the jet inputs; SoftCheck uses all PandoraPFOs) to its main
# MCParticle (charged: the top hit owner of its track; neutral: the main contributor to the
# cluster energy). Both are written to the reco file and RecoMCTruthLink
# goes into the JET_kt ntuple (r2m branches). Nothing in the reconstruction reads them (LCFIPlus
# names RecoMCTruthLink as MCPFORelation, but its PFOs are PFOfromTracks_cone), so tracks, PFOs,
# jets and vertices are unchanged. On by default from 3 Dec 2026.
TRK_MC_LINK = "SiTracksMCTruthLink"
PFO_MC_LINK = "RecoMCTruthLink"
MyRecoMCTruthLinker = MarlinProcessorWrapper("MyRecoMCTruthLinker")
MyRecoMCTruthLinker.OutputLevel = INFO
MyRecoMCTruthLinker.ProcessorType = "RecoMCTruthLinker"
MyRecoMCTruthLinker.Parameters = {
    "MCParticleCollection": [ MCP ],
    "TrackCollection": [ TRK_REFIT ],
    "TrackerHitsRelInputCollections": [ VXDB_r, VXDE_r, ITDB_r, ITDE_r, OTDB_r, OTDE_r ],
    "SimTrackerHitCollections": [ VXDB_s, VXDE_s, ITDB_s, ITDE_s, OTDB_s, OTDE_s ],
    "UseTrackerHitRelations": [ "true" ],
    "ClusterCollection": [ CLUSTER ],
    "SimCaloHitCollections": [ ECB_s, ECE_s, HCB_s, HCE_s, YDB_s, YDE_s ],
    "SimCalorimeterHitRelationNames": [ CALO_r, MUON_r ],
    "RecoParticleCollection": [ PFO_sel ],
    "FullRecoRelation": [ "false" ],
    "TrackMCTruthLinkName": [ TRK_MC_LINK ],
    "RecoMCTruthLinkName": [ PFO_MC_LINK ],
    "UsingParticleGun": [ "false" ],
    # the other outputs (inverse links, cluster and calo-hit links, skimmed MCParticles) stay off (empty defaults)
}

# FilterTracks for jets

FilterTrk_jets = MarlinProcessorWrapper("FilterTrk")
FilterTrk_jets.OutputLevel = INFO
FilterTrk_jets.ProcessorType = "FilterTracks"
FilterTrk_jets.Parameters = {
    "BarrelOnly": ["False"], # If true, just keep tracks with only barrel hits
    "Chi2Spatial":  ["0.1"], # Spatial chi squared
    "InputTrackCollectionName": [ TRK_ACTS ],
    "MinPt": ["0.5"], # Minimum transverse momentum
    "NHitsInner": ["-1"], # Minimum number of hits on inner tracker
    "NHitsOuter": ["-1"], # Minimum number of hits on outer tracker
    "NHitsVertex": ["0"], # Minimum number of hits on vertex detector
    "NHitsTotal": ["3"], # Minimum number of hits on track
    "MaxHoles": ["5"], # maximum number of holes
    "MaxOutliers": ["20"],
    "MinNdf": [ str(the_args.min_ndf) ], # minimum value for ndf (default 17, see --min-ndf)
    "OutputTrackCollectionName": [ TRK_FILTER ],
    "NNmethod": [""],
}

# Outer pass (--outer-pass). Measured on the 700 truth-linked pilot events (s-channel bb
# files 0-15, tc 0-11) with --seed-rmax 560: tracks seeded outside the vertex detector have
# no vertex hit and a median of 6 hits (ndf 12); unowned ones have 3. Keeping the nominal
# jet tracks plus the tracks with no vertex hit and ndf > 9 (at least 5 measurements)
# raised the b/c descendants with a jet track from 0.074 to 0.404 at 73-101 mm and from
# 0.026 to 0.405 at 101-164 mm (bb), added 2.8 tracks per event (3.1 in tc), 0.02-0.03 of
# them with no owner, and 99% of the owned ones have reco pT within 20% of the truth.
# ndf > 7 adds 0.7-0.8 unowned tracks per event. FilterTracks has no maximum for vertex
# hits, so the selection is made by construction: this pass seeds only from the IT barrel
# layers 17:2, 17:4 and 20:2 (164, 354, 554 mm) and, like CKFTrackingNoIl, does not
# propagate backwards, so its tracks carry no vertex hit. Seed windows as for
# --seed-rmax 560 (same reasons, including the phi search for the grid MinPt bug);
# CollisionRegion 3.5 mm and ImpactMax 3 mm stay, so displaced seeds pass only when they
# point back to the beam line (high pT). --ckf-init does not apply here.
# Chain: CKFTrackingOuter -> TrackDeduplicationOuter -> FilterTrk_outer; FilterTrk_jets
# writes SiTracks_Filtered_main; MergeOuter + TrackDeduplicationMerged give
# SiTracks_Filtered (what Refit reads), so a track found by both passes is kept once.
if the_args.outer_pass:
    CKFTrackingOuter = MarlinProcessorWrapper("CKFTrackingOuter")
    CKFTrackingOuter.OutputLevel = INFO
    CKFTrackingOuter.ProcessorType = "ACTSSeededCKFTrackingProc"
    CKFTrackingOuter.Parameters = dict(CKF_NOIL_DEFAULT)
    CKFTrackingOuter.Parameters.update({
        "SeedingLayers": ["17", "2", "17", "4", "20", "2"],
        "SeedFinding_RMax": ["560"], "SeedFinding_DeltaRMax": ["210"],
        "SeedFinding_DeltaRMaxTop": ["210"], "SeedFinding_DeltaRMaxBottom": ["200"],
        "SeedFinding_DeltaRMinTop": ["5"], "SeedFinding_ZMax": ["700"],
        "SeedFinding_phiTopBinLen": ["13"], "SeedFinding_phiBottomBinLen": ["13"],
        "TrackCollectionName": ["AllTracks_outer"],
        "SeedCollectionName": ["SeedTracks_outer"],
    })

    TrackDeduplicationOuter = MarlinProcessorWrapper("TrackDeduplicationOuter")
    TrackDeduplicationOuter.OutputLevel = INFO
    TrackDeduplicationOuter.ProcessorType = "ACTSDuplicateRemoval"
    TrackDeduplicationOuter.Parameters = {
        "InputTrackCollectionName": ["AllTracks_outer"],
        "OutputTrackCollectionName": ["SiTracks_outer"],
    }

    FilterTrk_outer = MarlinProcessorWrapper("FilterTrk_outer")
    FilterTrk_outer.OutputLevel = INFO
    FilterTrk_outer.ProcessorType = "FilterTracks"
    FilterTrk_outer.Parameters = {k: list(v) for k, v in FilterTrk_jets.Parameters.items()}
    FilterTrk_outer.Parameters.update({
        "InputTrackCollectionName": ["SiTracks_outer"],
        "NHitsVertex": ["-1"],   # no vertex hit required (these tracks have none)
        "MinNdf": ["9"],         # ndf > 9: at least 5 measurements
        "OutputTrackCollectionName": ["SiTracks_Filtered_outer"],
    })

    FilterTrk_jets.Parameters["OutputTrackCollectionName"] = ["SiTracks_Filtered_main"]

    MergeOuter = MarlinProcessorWrapper("MergeOuter")
    MergeOuter.OutputLevel = INFO
    MergeOuter.ProcessorType = "MergeCollections"
    MergeOuter.Parameters = {
        "InputCollections": ["SiTracks_Filtered_main", "SiTracks_Filtered_outer"],
        "OutputCollection": ["SiTracks_Filtered_merged"],
    }

    TrackDeduplicationMerged = MarlinProcessorWrapper("TrackDeduplicationMerged")
    TrackDeduplicationMerged.OutputLevel = INFO
    TrackDeduplicationMerged.ProcessorType = "ACTSDuplicateRemoval"
    TrackDeduplicationMerged.Parameters = {
        "InputTrackCollectionName": ["SiTracks_Filtered_merged"],
        "OutputTrackCollectionName": [ TRK_FILTER ],
    }

    if not the_args.keep_truth:
        LCIOWriter_all.Parameters["DropCollectionNames"] = (
            list(LCIOWriter_all.Parameters["DropCollectionNames"]) + ["SeedTracks_outer"])
    print("[outer pass] CKFTrackingOuter seeds from IT barrel 17:2, 17:4, 20:2; "
          "FilterTrk_outer: NHitsVertex -1, MinNdf 9; merged into " + TRK_FILTER)

#Calorimeter digitization optimized for jets

DDCaloDigi_jets = MarlinProcessorWrapper("DDCaloDigiHard")
DDCaloDigi_jets.OutputLevel = INFO
DDCaloDigi_jets.ProcessorType = "DDCaloDigi_BIB"
DDCaloDigi_jets.Parameters = {
                           "CalibECALMIP": ["33.6"],
                           "CalibHCALMIP": ["0.0001"],
                           "CalibrECAL": ["1.3", "1.3"],
                           "CalibrHCALBarrel": ["49.2031079063"],
                           "CalibrHCALEndcap": ["53.6263377733"],
                           "CalibrHCALOther": ["62.2125698179"],
                           "CrilinBarrelThreshold": ["2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2."],
                           "CrilinBarrelTimeMax": ["2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2."],
                           "CrilinBarrelTimeMin": ["-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1."],
                           "CrilinEndcapThreshold": ["2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2."],
                           "CrilinEndcapTimeMax": ["2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2.", "2."],
                           "CrilinEndcapTimeMin": ["-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1.", "-1."],
                           "CrilinPreselectionTimeCut": ["0.5"],
                           "SignalDecayConstant": ["10."],
                           "SignalTriggerThresholdsBarrel": ["40.", "40.", "40.", "40.", "40.", "40."],
                           "SignalTriggerThresholdsEndcap" : ["40.", "40.", "40.", "40.", "40.", "40."],
                           "TriggerBlindTime": ["-0.1"],
                           "ECALBarrelTimeWindowMax": ["25"],
                           "ECALCollections": [ ECB_s, ECE_s ],
                           "ECALCorrectTimesForPropagation": ["1"],
                           "ECALDeltaTimeHitResolution": ["10"],
                           "ECALEndcapCorrectionFactor": ["1.0"],
                           "ECALEndcapTimeWindowMax": ["25"],
                           "ECALGapCorrection": ["0"],
                           "ECALGapCorrectionFactor": ["1"],
                           "ECALLayers": ["41", "100"],
                           "ECALModuleGapCorrectionFactor": ["0.0"],
                           "ECALOutputCollection0": [ ECB_d ],
                           "ECALOutputCollection1": [ ECE_d ],
                           "ECALSimpleTimingCut": ["true"],
                           "ECALThreshold": ["0.002"],
                           "ECALThresholdUnit": ["GeV"],
                           "ECALTimeResolution": ["10"],
                           "ECALTimeWindowMin": ["-1"],
                           "ECAL_PPD_N_Pixels": ["10000"],
                           "ECAL_PPD_N_Pixels_uncertainty": ["0.05"],
                           "ECAL_PPD_PE_per_MIP": ["7"],
                           "ECAL_apply_realistic_digi": ["0"],
                           "ECAL_deadCellRate": ["0"],
                           "ECAL_deadCell_memorise": ["false"],
                           "ECAL_default_layerConfig": ["000000000000000"],
                           "ECAL_elec_noise_mips": ["0"],
                           "ECAL_maxDynamicRange_MIP": ["2500"],
                           "ECAL_miscalibration_correl": ["0"],
                           "ECAL_miscalibration_uncorrel": ["0"],
                           "ECAL_miscalibration_uncorrel_memorise": ["false"],
                           "ECAL_pixel_spread": ["0.05"],
                           "ECAL_strip_absorbtionLength": ["1e+06"],
                           "ECAL_use_Crilin": ["true"],
                           "HCALBarrelTimeWindowMax": ["25."],
                           "HCALCollections": [ HCB_s, HCE_s ],
                           "HCALCorrectTimesForPropagation": ["1"],
                           "HCALDeltaTimeHitResolution": ["10"],
                           "HCALEndcapCorrectionFactor": ["1.000"],
                           "HCALEndcapTimeWindowMax": ["25."],
                           "HCALGapCorrection": ["0"],
                           "HCALLayers": ["100"],
                           "HCALModuleGapCorrectionFactor": ["0.5"],
                           "HCALOutputCollection0": [ HCB_d ],
                           "HCALOutputCollection1": [ HCE_d ],
                           "HCALSimpleTimingCut": ["true"],
                           "HCALThreshold": ["0.002"],
                           "HCALThresholdUnit": ["GeV"],
                           "HCALTimeResolution": ["10"],
                           "HCALTimeWindowMin": ["-1"],
                           "HCAL_PPD_N_Pixels": ["400"],
                           "HCAL_PPD_N_Pixels_uncertainty": ["0.05"],
                           "HCAL_PPD_PE_per_MIP": ["10"],
                           "HCAL_apply_realistic_digi": ["0"],
                           "HCAL_deadCellRate": ["0"],
                           "HCAL_deadCell_memorise": ["false"],
                           "HCAL_elec_noise_mips": ["0"],
                           "HCAL_maxDynamicRange_MIP": ["200"],
                           "HCAL_miscalibration_correl": ["0"],
                           "HCAL_miscalibration_uncorrel": ["0"],
                           "HCAL_miscalibration_uncorrel_memorise": ["false"],
                           "HCAL_pixel_spread": ["0"],
                           "Histograms": ["0"],
                           "IfDigitalEcal": ["0"],
                           "IfDigitalHcal": ["0"],
                           "MapsEcalCorrection": ["0"],
                           "RelationOutputCollection": [ CALO_r ],
                           "RootFile": ["Digi_SiW.root"],
                           "StripEcal_default_nVirtualCells": ["9"],
                           "UseEcalTiming": ["1"],
                           "UseHcalTiming": ["1"],
                           "energyPerEHpair": ["1000"]
                           }

DDCaloDigi_jets.Parameters["CrilinBarrelThreshold"] = ["150.", "150.", "150.", "50.", "50.", "50.", "20.", "20.", "20.", "15.", "15.", "15.", "10.", "10.", "10.", "10.", "10.", "10."]
DDCaloDigi_jets.Parameters["CrilinEndcapThreshold"] = ["400.", "250.", "250.", "160.", "110.", "80.", "80.", "50.", "40.", "50.", "30.", "20.", "40.", "20.", "10.", "40.", "10.", "10."]
DDCaloDigi_jets.Parameters["CrilinBarrelTimeMin"] = ["-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1"]
DDCaloDigi_jets.Parameters["CrilinEndcapTimeMin"] = ["-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1", "-0.1" ]
DDCaloDigi_jets.Parameters["CrilinBarrelTimeMax"] = ["0.2", "0.12",  "0.1",  "0.2", "0.12", "0.1", "0.2", "0.15", "0.15",  "0.2", "0.15", "0.15", "0.25", "0.2", "0.2", "0.3", "0.25", "0.3"]
DDCaloDigi_jets.Parameters["CrilinEndcapTimeMax"] = ["0.2", "0.1", "0.3",  "0.3", "0.3", "0.3",  "0.3", "0.3", "0.3", "0.3", "0.3", "0.3",  "0.2",  "0.3", "0.3", "0.2", "0.3", "0.3"]
DDCaloDigi_jets.Parameters["SignalTriggerThresholdsBarrel"] = ["150.", "50.", "20.", "15.", "10.", "10."]
DDCaloDigi_jets.Parameters["SignalTriggerThresholdsEndcap"] = ["250.", "80.", "40.", "20.", "10.", "10."]

#DDMarlinPandora conf optimized for jets

DDMarlinPandora_jets = MarlinProcessorWrapper("DDMarlinPandora")
DDMarlinPandora_jets.OutputLevel = INFO
DDMarlinPandora_jets.ProcessorType = "DDPandoraPFANewProcessor"
DDMarlinPandora_jets.Parameters = {
    "ClusterCollectionName": [ CLUSTER ],
    "CreateGaps": ["false"],
    "CurvatureToMomentumFactor": ["0.00015"],
    "D0TrackCut": ["5000"],
    "D0UnmatchedVertexTrackCut": ["5000"],
    "DigitalMuonHits": ["0"],
    "ECalBarrelNormalVector": ["0", "0", "1"],
    "ECalCaloHitCollections": [ECB_d, ECE_d],
    "ECalMipThreshold": ["0.5"],
    "ECalScMipThreshold": ["0"],
    "ECalScToEMGeVCalibration": ["1"],
    "ECalScToHadGeVCalibrationBarrel": ["1"],
    "ECalScToHadGeVCalibrationEndCap": ["1"],
    "ECalScToMipCalibration": ["1"],
    "ECalSiMipThreshold": ["0"],
    "ECalSiToEMGeVCalibration": ["1"],
    "ECalSiToHadGeVCalibrationBarrel": ["1"],
    "ECalSiToHadGeVCalibrationEndCap": ["1"],
    "ECalSiToMipCalibration": ["1"],
    "ECalToEMGeVCalibration": ["1"],
    "ECalToHadGeVCalibrationBarrel": ["1"],
    "ECalToHadGeVCalibrationEndCap": ["1"],
    "ECalToMipCalibration": ["181.818"],
    "EMConstantTerm": ["0.01"],
    "EMStochasticTerm": ["0.15"],
    "FinalEnergyDensityBin": ["110."],
    "HCalBarrelNormalVector": ["0", "0", "1"],
    "HCalCaloHitCollections": [HCB_d, HCE_d],
    "HCalMipThreshold": ["0.3"],
    "HCalToEMGeVCalibration": ["1.02373335516"],
    "HCalToHadGeVCalibration": ["1.01799349172"],
    "HCalToMipCalibration": ["40.8163"],
    "HadConstantTerm": ["0.03"],
    "HadStochasticTerm": ["0.6"],
    "InputEnergyCorrectionPoints": [],
    "KinkVertexCollections": ["KinkVertices"],
    "LayersFromEdgeMaxRearDistance": ["250"],
    "MCParticleCollections": [ MCP ],
    "MaxBarrelTrackerInnerRDistance": ["200"],
    "MaxClusterEnergyToApplySoftComp": ["2000."],
    "MaxHCalHitHadronicEnergy": ["1000000"],
    "MaxTrackHits": ["5000"],
    "MaxTrackSigmaPOverP": ["5000"],
    "MinBarrelTrackerHitFractionOfExpected": ["0"],
    "MinCleanCorrectedHitEnergy": ["0.1"],
    "MinCleanHitEnergy": ["0.5"],
    "MinCleanHitEnergyFraction": ["0.01"],
    "MinFtdHitsForBarrelTrackerHitFraction": ["0"],
    "MinFtdTrackHits": ["0"],
    "MinMomentumForTrackHitChecks": ["0"],
    "MinTpcHitFractionOfExpected": ["0"],
    "MinTrackECalDistanceFromIp": ["0"],
    "MinTrackHits": ["0"],
    "MuonBarrelBField": ["-1.34"],
    "MuonCaloHitCollections": [MuD_d],
    "MuonEndCapBField": ["0.01"],
    "MuonHitEnergy": ["0.5"],
    "MuonToMipCalibration": ["19607.8"],
    "NEventsToSkip": ["0"],
    "NOuterSamplingLayers": ["3"],
    "OutputEnergyCorrectionPoints": [],
    "PFOCollectionName": [ PFO ],
    "PandoraSettingsXmlFile": [ "conf/PandoraSettings/PandoraSettingsJets.xml" ],
    "ProngVertexCollections": ["ProngVertices"],
    "ReachesECalBarrelTrackerOuterDistance": ["-100"],
    "ReachesECalBarrelTrackerZMaxDistance": ["-50"],
    "ReachesECalFtdZMaxDistance": ["1"],
    "ReachesECalMinFtdLayer": ["0"],
    "ReachesECalNBarrelTrackerHits": ["0"],
    "ReachesECalNFtdHits": ["0"],
    "RelCaloHitCollections": [CALO_r, MUON_r],
    "RelTrackCollections": [ TRK_REFIT_r ],
    "ShouldFormTrackRelationships": ["1"],
    "ShouldUseTrackSeed": ["false"],
    "SoftwareCompensationEnergyDensityBins": ["0", "2.", "5.", "7.5", "9.5", "13.", "16.", "20.", "23.5", "28.", "33.", "40.", "50.", "75.", "100."],
    "SoftwareCompensationWeights": ["1.61741", "-0.00444385", "2.29683e-05", "-0.0731236", "-0.00157099", "-7.09546e-07", "0.868443", "1.0561", "-0.0238574"],
    "SplitVertexCollections": ["SplitVertices"],
    "StartVertexAlgorithmName": ["PandoraPFANew"],
    "StartVertexCollectionName": [ VTX_start ],
    "StripSplittingOn": ["0"],
    "TrackCollections": [ TRK_REFIT ],
    "TrackCreatorName": ["DDTrackCreatorCLIC"],
    "TrackStateTolerance": ["0"],
    "TrackSystemName": ["DDKalTest"],
    "UnmatchedVertexTrackMaxEnergy": ["5000"],
    "UseEcalScLayers": ["0"],
    "UseNonVertexTracks": ["1"],
    "UseOldTrackStateCalculation": ["0"],
    "UseUnmatchedNonVertexTracks": ["1"],
    "UseUnmatchedVertexTracks": ["1"],
    "V0VertexCollections": ["V0Vertices"],
    "YokeBarrelNormalVector": ["0", "0", "1"],
    "Z0TrackCut": ["10000"],
    "Z0UnmatchedVertexTrackCut": ["5000"],
    "ZCutForNonVertexTracks": ["10000"],
    "CrilinBarrelOffsets": ["442.9","367.7","220.0",  "96.99","76.38","37.8",  "26.43","19.0","8.787",  "8.255","6.482","4.93",  "0.","0.","0.",  "0.","0.","0."],
    "CrilinEndcapOffsets": ["296.4","221.6","150.4",  "95.44","57.78","37.8",  "33.38","17.05","9.763",  "0.","0.","0.",  "0.","0.","0.",  "0.","0.","0."]
}


#PandoraPFO selector optimized for jets
#At least for now it is basically a pass through

PFOSelection_jets = MarlinProcessorWrapper("PFOSelection")
PFOSelection_jets.OutputLevel = INFO
PFOSelection_jets.ProcessorType = "CLICPfoSelector"
PFOSelection_jets.Parameters = {
    "ChargedPfoLooseTimingCut": ["1000"],
    "ChargedPfoNegativeLooseTimingCut": ["-1000"],
    "ChargedPfoNegativeTightTimingCut": ["-1000"],
    "ChargedPfoPtCut": ["0"],
    "ChargedPfoPtCutForLooseTiming": ["0"],
    "ChargedPfoTightTimingCut": ["1000"],
    "CheckKaonCorrection": ["0"],
    "CheckProtonCorrection": ["0"],
    "ClusterLessPfoTrackTimeCut": ["1000"],
    "CorrectHitTimesForTimeOfFlight": ["0"],
    "DisplayRejectedPfos": ["1"],
    "DisplaySelectedPfos": ["1"],
    "FarForwardCosTheta": ["0.975"],
    "ForwardCosThetaForHighEnergyNeutralHadrons": ["0.95"],
    "ForwardHighEnergyNeutralHadronsEnergy": ["1000"],
    "HCalBarrelLooseTimingCut": ["2000"],
    "HCalBarrelTightTimingCut": ["1000"],
    "HCalEndCapTimingFactor": ["1"],
    "InputPfoCollection": [ PFO ],
    "KeepKShorts": ["1"],
    "MaxMomentumForClusterLessPfos": ["1000"],
    "MinECalHitsForTiming": ["0"],
    "MinHCalEndCapHitsForTiming": ["0"],
    "MinMomentumForClusterLessPfos": ["0"],
    "MinPtForClusterLessPfos": ["0"],
    "MinimumEnergyForNeutronTiming": ["0"],
    "Monitoring": ["0"],
    "MonitoringPfoEnergyToDisplay": ["1"],
    "NeutralFarForwardLooseTimingCut": ["1000"],
    "NeutralFarForwardTightTimingCut": ["1000"],
    "NeutralHadronBarrelPtCutForLooseTiming": ["1000"],
    "NeutralHadronLooseTimingCut": ["1000"],
    "NeutralHadronPtCut": ["0"],
    "NeutralHadronPtCutForLooseTiming": ["0"],
    "NeutralHadronTightTimingCut": ["1000"],
    "PhotonFarForwardLooseTimingCut": ["1000"],
    "PhotonFarForwardTightTimingCut": ["1000"],
    "PhotonLooseTimingCut": ["1000"],
    "PhotonPtCut": ["0"],
    "PhotonPtCutForLooseTiming": ["0"],
    "PhotonTightTimingCut": ["1000"],
    "PtCutForTightTiming": ["0"],
    "SelectedPfoCollection": [ PFO_sel ],
    "UseClusterLessPfos": ["1"],
    "UseNeutronTiming": ["0"]
}

MyTrueMCintoRecoForJets = MarlinProcessorWrapper("MyTrueMCintoRecoForJets")
MyTrueMCintoRecoForJets.OutputLevel = INFO
MyTrueMCintoRecoForJets.ProcessorType = "TrueMCintoRecoForJets"
MyTrueMCintoRecoForJets.Parameters = {
                                      "MCParticleInputCollectionName": ["MCPhysicsParticle"],
                                      "RECOParticleCollectionName": ["MCParticlePandoraPFOs"],
                                      "RecoParticleInputCollectionName": ["PandoraPFOs"],
                                      "RecoParticleNoLeptonCollectionName": ["PandoraPFOsNoLeptons"],
                                      "cosAngle_pfo_lepton": ["0.995"],
                                      "ignoreNeutrinosInMCJets": ["true"],
                                      "vetoBosonLeptons": ["false"],
                                      "vetoBosonLeptonsOnReco": ["false"]
                                      }

MyFastGenJetProcessor = MarlinProcessorWrapper("MyFastGenJetProcessor")
MyFastGenJetProcessor.OutputLevel = INFO
MyFastGenJetProcessor.ProcessorType = "FastJetProcessor"
MyFastGenJetProcessor.Parameters = {
                                    "algorithm": ["kt_algorithm", "0.5"],
                                    "clusteringMode": ["Inclusive", "5"],
                                    "jetOut": ["GenJet_VLC"],
                                    "recParticleIn": ["MCParticlePandoraPFOs"],
                                    "recParticleOut": ["MCParticlePandoraPFOsInJet"],
                                    "recombinationScheme": ["E_scheme"],
                                    "storeParticlesInJets": ["true"]
                                    }


MyJetAnalyzer = MarlinProcessorWrapper("MyJetAnalyzer")
MyJetAnalyzer.OutputLevel = INFO
MyJetAnalyzer.ProcessorType = "JetAnalyzer"
MyJetAnalyzer.Parameters = {
                            "GenJetCollection": ["GenJet_VLC"],
                            "MCParticleCollectionName": ["MCParticle"],
                            "OutputRootFileName": [the_args.tupleout],
                            "RECOParticleCollectionName": ["PandoraPFOs"],
                            "ProcessName": ["dijet"],
                            #"RecoJetCollection": ["JetOut_kt"],
                            "RecoJetCollection": ["BuildUpVertices_RP"],
                            "doDiBosonChecks": ["false"],
                            "fillMEInfo": ["true"]
                            }



### Modify timing threshold (by Massimo C.)
DDSimpleMuonDigi.Parameters["CalibrMUON"] = ["1."]
DDSimpleMuonDigi.Parameters["MuonTimeThreshold"] = ["1e-07"]
DDSimpleMuonDigi.Parameters["MuonThreshold"] = ["1e-07"]

#### Execution list

algList.append(AIDA)
algList.append(EventNumber)
algList.append(Config)
algList.append(DD4hep)

# Overlay
if the_args.overlay == "full":
    algList.append(OverlayBIB)  # Config.OverlayBIB
elif the_args.overlay == "trimmed":
    algList.append(OverlayTrimmed)  # Config.OverlayTrimmed
elif the_args.overlay == "none":
    algList.append(OverlayFalse)  # Config.OverlayFalse
elif the_args.overlay == "test":
    algList.append(OverlayTest)  # Config.OverlayTest

# Digitization
algList.append(VXDBarrelDigitiser)
algList.append(VXDEndcapDigitiser)
algList.append(InnerPlanarDigiProcessor)
algList.append(InnerEndcapPlanarDigiProcessor)
algList.append(OuterPlanarDigiProcessor)
algList.append(OuterEndcapPlanarDigiProcessor)
algList.append(DDCaloDigi_jets)
algList.append(DDSimpleMuonDigi)

# Tracking
algList.append(CKFTrackingNoIl)
algList.append(TrackDeduplication)
algList.append(FilterTrk_jets)
if the_args.outer_pass:
    algList.append(CKFTrackingOuter)
    algList.append(TrackDeduplicationOuter)
    algList.append(FilterTrk_outer)
    algList.append(MergeOuter)
    algList.append(TrackDeduplicationMerged)
algList.append(Refit)

# Calo
algList.append(DDMarlinPandora_jets)
algList.append(PFOSelection_jets)
algList.append(MyRecoMCTruthLinker)

# Jet
algList.append(FastJetProcessor_kt)

# Cone tracking
algList.append(FilterHitsJets)
algList.append(CKFTrackingFilteredHits)
algList.append(TrackDeduplicationCone)
algList.append(FilterTracksCone)
algList.append(TrackDeduplicationSecond)

# Vertex finder
algList.append(TrkToPFOConverter)
algList.append(VertexFinder)

# root tuple
algList.append(MyTrueMCintoRecoForJets)
algList.append(MyFastGenJetProcessor)
algList.append(MyJetAnalyzer)
# TrueJets first: it sets the MCParticle indices that JET_kt's r2m relation branches point to
algList.append(TrueJets)
algList.append(JET_kt_LCTuple)

# Output
algList.append(LCIOWriter_all)
#algList.append(LCIOWriter_light)

from Configurables import ApplicationMgr
ApplicationMgr( TopAlg = algList,
                EvtSel = 'NONE',
                EvtMax   = the_args.nevt,
                ExtSvc = [evtsvc],
                OutputLevel = DEBUG
              )
