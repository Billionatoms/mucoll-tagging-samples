#!/usr/bin/env python3
"""
check_truth_link.py -- coverage and truth-link check of a production's ntuples.

For each sample folder (e.g. .../s-channel/dijets/bb_dijets) it looks at
<sample>/<subdir>/tuples_<s>_incl_<NNNNN>.root and reports

  coverage  expected indices (--range) against the files present: missing,
            unexpected, unreadable, empty;
  link      every file has the stock LCTuple relation branches of RecoMCTruthLink
            in JET_kt (r2mnrel, r2mf, r2mt, r2mw) with links in it (files made
            before 3 Dec 2026 have none);
  deep      for every --deep'th file, event by event: each r2mf is a row of the rc
            block and each row has one link, r2mt >= 0; each jet daughter (up to
            the 200 stored) matches exactly one rc row by four-momentum and that
            row has a link; counts charged and neutral daughters with a link and
            links whose particle is beyond the TrueJets MC block (r2mt >= nmcp).

Prints a table and "RESULT: OK" or "RESULT: PROBLEMS" with the indices to redo.

Needs PyROOT and numpy (both in the MuSIC container):
  validation/in_container.sh python3 validation/check_truth_link.py \\
      /mnt/lustre/scratch/epp/$USER/new_mucoll_samples/s-channel/dijets/bb_dijets --range 0-399
  # several samples, every 10th file checked in depth, list missing indices
  validation/in_container.sh python3 validation/check_truth_link.py --range 0-399 --deep 10 \\
      $B/dijets/bb_dijets $B/dijets/cc_dijets $B/dijets/qq_dijets $B/mumutc
"""
import argparse, glob, os, re, sys

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("samples", nargs="+", help="sample folders holding <subdir>/tuples_*.root")
p.add_argument("--subdir", default="ntuples_outer", help="ntuple folder under each sample (default ntuples_outer)")
p.add_argument("--range", default="", help="expected indices, e.g. 0-399 or 0-39,400-404 (default: no coverage check)")
p.add_argument("--deep", type=int, default=1, help="check the links in depth in every N-th file (default 1: all; 0: none)")
args = p.parse_args()

import numpy as np
import ROOT
ROOT.gErrorIgnoreLevel = ROOT.kError


def parse_range(s):
    out = set()
    for part in filter(None, s.split(",")):
        a, _, b = part.partition("-")
        out.update(range(int(a), int(b or a) + 1))
    return out


def rng(xs):
    xs = sorted(xs); out = []; i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[j + 1] == xs[j] + 1:
            j += 1
        out.append(str(xs[i]) if i == j else f"{xs[i]}-{xs[j]}"); i = j + 1
    return ",".join(out)


def arr(view, n, dtype):
    return np.frombuffer(view, dtype=dtype, count=n) if n > 0 else np.zeros(0, dtype)


R2M = ("r2mnrel", "r2mf", "r2mt", "r2mw")
DAU = ("daughters_PX", "daughters_PY", "daughters_PZ", "daughters_E")
RC = ("rcmox", "rcmoy", "rcmoz", "rcene")


def deep_check(t, nmcp_of):
    s = dict(events=0, bad_rel=0, dup_row=0, row_nolink=0, dau=0, dau_nomatch=0, dau_multi=0,
             charged=0, charged_link=0, neutral=0, neutral_link=0, beyond_block=0)
    for e in range(t.GetEntries()):
        t.GetEntry(e)
        s["events"] += 1
        nrec, nrel, njet = int(t.nrec), int(t.r2mnrel), int(t.njet)
        f, mc = arr(t.r2mf, nrel, np.int32), arr(t.r2mt, nrel, np.int32)
        s["bad_rel"] += int(np.sum((f < 0) | (f >= nrec) | (mc < 0)))
        s["dup_row"] += nrel - len(set(f.tolist()))
        s["row_nolink"] += nrec - len(set(f[(f >= 0) & (f < nrec)].tolist()))
        nm = nmcp_of(e)
        s["beyond_block"] += int(np.sum(mc >= nm)) if nm is not None else 0
        linked = set(f.tolist())
        rows = {}
        rc = np.stack([arr(getattr(t, b), nrec, np.float32) for b in RC], axis=1)
        for i, key in enumerate(map(tuple, rc.tolist())):
            rows.setdefault(key, []).append(i)
        nd = arr(t.ndaughters, njet, np.int32)
        d = [arr(getattr(t, b), njet * 200, np.float32).reshape(njet, 200) for b in DAU]
        q = arr(t.daughters_Q, njet * 200, np.float32).reshape(njet, 200)
        for j in range(njet):
            for k in range(min(int(nd[j]), 200)):
                s["dau"] += 1
                hit = rows.get((float(d[0][j, k]), float(d[1][j, k]), float(d[2][j, k]), float(d[3][j, k])))
                if not hit:
                    s["dau_nomatch"] += 1; continue
                if len(hit) > 1:
                    s["dau_multi"] += 1
                c = "charged" if q[j, k] != 0 else "neutral"
                s[c] += 1
                s[c + "_link"] += hit[0] in linked
    return s


problems = {}
print(f"{'sample':14s} {'files':>6s} {'missing':>8s} {'extra':>6s} {'unread':>7s} {'nolink':>7s} {'events':>8s} {'deep':>5s}"
      f" {'dau no rc':>9s} {'charged linked':>15s} {'neutral linked':>15s} {'beyond MC':>9s} {'bad rel':>8s}")
expected = parse_range(args.range) if args.range else None
for sd in args.samples:
    name = os.path.basename(os.path.normpath(sd))
    files = {}
    for fn in glob.glob(os.path.join(sd, args.subdir, "tuples_*_incl_*.root")):
        m = re.search(r"_(\d+)\.root$", fn)
        if m:
            files[int(m.group(1))] = fn
    missing = sorted(expected - set(files)) if expected is not None else []
    extra = sorted(set(files) - expected) if expected is not None else []
    unread, nolink, events, ndeep = [], [], 0, 0
    tot = {}
    for n, (idx, fn) in enumerate(sorted(files.items())):
        tf = ROOT.TFile.Open(fn)
        t = tf.Get("JET_kt") if tf and not tf.IsZombie() else None
        if not t or t.GetEntries() == 0:
            unread.append(idx); continue
        events += t.GetEntries()
        names = {b.GetName() for b in t.GetListOfBranches()}
        if not all(b in names for b in R2M) or t.Draw("r2mnrel", "r2mnrel>0", "goff") == 0:
            nolink.append(idx); continue
        if args.deep and n % args.deep == 0:
            tj = tf.Get("TrueJets")
            nmcp = None
            if tj:
                tj.SetBranchStatus("*", 0); tj.SetBranchStatus("nmcp", 1)
                nmcp = lambda e, tj=tj: (tj.GetEntry(e), int(tj.nmcp))[1]
            t.SetBranchStatus("*", 0)
            for b in R2M + DAU + RC + ("nrec", "njet", "ndaughters", "daughters_Q"):
                t.SetBranchStatus(b, 1)
            s = deep_check(t, nmcp)
            ndeep += 1
            for k, v in s.items():
                tot[k] = tot.get(k, 0) + v
            if s["bad_rel"] or s["dup_row"] or s["row_nolink"] or s["dau_nomatch"] or s["charged"] != s["charged_link"]:
                problems.setdefault(name, set()).add(idx)
        tf.Close()
    bad = set(missing) | set(unread) | set(nolink)
    if bad:
        problems.setdefault(name, set()).update(bad)
    pct = lambda a, b: f"{tot.get(a, 0)}/{tot.get(b, 0)}"
    print(f"{name:14s} {len(files):6d} {len(missing):8d} {len(extra):6d} {len(unread):7d} {len(nolink):7d} {events:8d} {ndeep:5d}"
          f" {tot.get('dau_nomatch', 0):9d} {pct('charged_link', 'charged'):>15s} {pct('neutral_link', 'neutral'):>15s}"
          f" {tot.get('beyond_block', 0):9d} {tot.get('bad_rel', 0) + tot.get('dup_row', 0) + tot.get('row_nolink', 0):8d}")
    for lab, xs in (("missing", missing), ("unexpected", extra), ("unreadable or empty", unread), ("no truth link", nolink)):
        if xs:
            print(f"   {lab}: {rng(xs)}")

if problems:
    print("RESULT: PROBLEMS " + "; ".join(f"{k} {rng(v)}" for k, v in problems.items()))
else:
    print("RESULT: OK")
