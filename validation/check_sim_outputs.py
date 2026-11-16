#!/usr/bin/env python3
"""
check_sim_outputs.py -- check that the sim files of a generated sample are all there
and complete, before the reco is run on them.

scripts/run_sim.sh checks every sim file event by event against its HepMC3 file
(scripts/check_sim.py) and only then publishes it: the .slcio is copied under a
.part name and renamed, and the provenance .json is written last. A sim file
counts as complete here when both are present, the .slcio is over 10 kB, and the
event count in the .json is what its generator file gives: SIM_EVENTS (25), or
fewer for the last chunk of a short generator file. The expected indices come
from the generator metadata (gen/gen_<q>_incl_NNNN.json, events_hepmc3), limited
to --range.

Also reported: leftover .part files, sim files with no generator chunk, and the
repo commit, steering hash, image and host of the complete files, with the
indices made from a dirty repo tree.

Plain Python, no ROOT or LCIO needed:
  python3 validation/check_sim_outputs.py /data/s-channel/dijets/cc_dijets --range 0-3999
Prints "RESULT: OK", or "RESULT: REDO <indices>" to rerun with
batch/slurm/submit_gensim.sh sim <sample> --range ...
"""
import argparse, collections, glob, json, os, re, sys

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("sample_dir", help="the sample directory holding gen/ and sim/, e.g. .../s-channel/dijets/cc_dijets")
p.add_argument("--range", help="sim file indices A-B to check (default: every chunk of every generator file)")
p.add_argument("--events-per-gen", type=int, default=10000, help="EVENTS_PER_JOB of the process (default 10000)")
p.add_argument("--sim-events", type=int, default=25, help="SIM_EVENTS of the process (default 25)")
args = p.parse_args()
D = args.sample_dir.rstrip("/")

gen_json = sorted(glob.glob(f"{D}/gen/gen_*_incl_[0-9][0-9][0-9][0-9].json"))
if not gen_json:
    sys.exit(f"no generator metadata in {D}/gen")
flavours = {re.search(r"gen_(.+)_incl_\d{4}\.json$", f).group(1) for f in gen_json}
if len(flavours) != 1:
    sys.exit(f"more than one sample in {D}/gen: {sorted(flavours)}")
q = flavours.pop()

lo, hi = 0, float("inf")
if args.range:
    m = re.fullmatch(r"(\d+)-(\d+)", args.range)
    if not m:
        sys.exit("--range must look like 0-3999")
    lo, hi = int(m.group(1)), int(m.group(2))

gens = {int(re.search(r"_(\d{4})\.json$", f).group(1)): json.load(open(f))["events_hepmc3"] for f in gen_json}
per_file = args.events_per_gen // args.sim_events
expected = {}  # sim index -> events it should hold
for j, n in gens.items():
    for k in range(per_file):
        i, skip = j * per_file + k, k * args.sim_events
        if lo <= i <= hi and skip < n:
            expected[i] = min(args.sim_events, n - skip)

missing, no_json, no_slcio, small, bad_events, dirty = [], [], [], [], [], []
commits, steering, images, hosts = (collections.Counter() for _ in range(4))
total = 0
for i, nexp in sorted(expected.items()):
    s, js = f"{D}/sim/sim_{q}_incl_{i:05d}.slcio", f"{D}/sim/sim_{q}_incl_{i:05d}.json"
    hs, hj = os.path.isfile(s), os.path.isfile(js)
    if not hs and not hj: missing.append(i); continue
    if not hj: no_json.append(i); continue
    if not hs: no_slcio.append(i); continue
    if os.path.getsize(s) <= 10000: small.append(i); continue
    prov = json.load(open(js))
    if prov["events"] != nexp: bad_events.append((i, prov["events"], nexp)); continue
    commit = prov.get("repo_commit") or "?"
    commits[commit[:7] + ("-dirty" if commit.endswith("-dirty") else "")] += 1
    if commit.endswith("-dirty"): dirty.append(i)
    steering[(prov.get("steering_sha256") or "?")[:12]] += 1
    images[prov.get("image", "?")] += 1
    hosts[prov.get("host", "?").split(".")[0]] += 1
    total += prov["events"]

parts = sorted(glob.glob(f"{D}/sim/*.part"))
found = [re.search(r"_(\d{5})\.slcio$", f) for f in glob.glob(f"{D}/sim/sim_{q}_incl_*.slcio")]
extra = sorted(int(m.group(1)) for m in found
               if m and lo <= int(m.group(1)) <= hi and int(m.group(1)) not in expected)
short_gen = {j: n for j, n in gens.items() if n != args.events_per_gen}


def rng(xs):
    out = []
    for x in sorted(xs):
        if out and x == out[-1][1] + 1: out[-1][1] = x
        else: out.append([x, x])
    return ",".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out) or "-"


ok = len(expected) - len(missing) - len(no_json) - len(no_slcio) - len(small) - len(bad_events)
span = args.range or "all"
print(f"sample {q}, {D}")
print(f"gen files with metadata : {len(gens)}  (not {args.events_per_gen} events: {short_gen or 'none'})")
print(f"sim files expected      : {len(expected)}  (indices {span})")
print(f"complete and checked    : {ok}  ({total} events)")
print(f"missing                 : {len(missing)}  {rng(missing)}")
print(f"slcio without .json     : {len(no_json)}  {rng(no_json)}")
print(f".json without slcio     : {len(no_slcio)}  {rng(no_slcio)}")
print(f"slcio under 10 kB       : {len(small)}  {rng(small)}")
print(f"wrong event count       : {len(bad_events)}  {bad_events[:10]}")
print(f"leftover .part files    : {len(parts)}  {parts[:5]}")
print(f"slcio with no gen chunk : {len(extra)}  {rng(extra)}")
print(f"repo commits            : {dict(commits)}")
if dirty:
    print(f"  from a dirty tree     : {rng(dirty)}")
print(f"steering sha256         : {dict(steering)}")
print(f"images                  : {dict(images)}")
print(f"hosts                   : {dict(sorted(hosts.items()))}")
redo = sorted(missing + no_json + no_slcio + small + [b[0] for b in bad_events])
print(f"RESULT: {'OK' if not redo and not parts else 'REDO ' + rng(redo)}")
