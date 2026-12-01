"""Plausible-but-wrong baseline (expected to FAIL the edge-case tests).

A typical first attempt: lowercases, splits on spaces/hyphens, applies the
equivalence table and token Jaccard, but
  - takes the latest event per list entry, ignoring as_of (future events apply),
  - uses one 0.75 threshold for every program and ignores entity/individual type,
  - does not strip legal forms, has no "Abd al-" rule, no NFKD, no apostrophe rule,
  - compares identifiers as raw strings and has no identifier-conflict rule,
  - suppresses any alert with a false-positive disposition, whatever its date,
  - multiplies ownership percentages down chains instead of applying the 50% rule
    to each company in turn.
"""
import csv
import re
import sys
from pathlib import Path


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def screen(input_dir, as_of, out_path):
    d = Path(input_dir)
    eq = {r["variant"]: r["canonical"] for r in _read(d / "equivalences.csv")}

    def toks(n):
        return {eq.get(t, t) for t in re.split(r"[\s\-]+", n.lower()) if t and t not in ("al", "el")}

    active = {}
    for e in sorted(_read(d / "list_events.csv"), key=lambda e: e["event_id"]):
        if e["action"] == "REMOVE":
            active.pop(e["list_id"], None)
        else:
            active[e["list_id"]] = e
    fps = {(r["customer_id"], r["list_id"]) for r in _read(d / "dispositions.csv")
           if r["decision"] == "FALSE_POSITIVE"}

    alerts = []
    for c in _read(d / "customers.csv"):
        ct = toks(c["full_name"])
        for lid, w in active.items():
            if c["id_number"] and c["id_number"] in w["id_numbers"].split("|"):
                alerts.append([c["customer_id"], lid, w["program"], "1.0000", "id", "OPEN"])
                continue
            if w["dob"] and not c["dob"].startswith(w["dob"]):
                continue
            if w["nationality"] and c["nationality"] and w["nationality"] != c["nationality"]:
                continue
            names = [("primary", w["primary_name"])] + [("alias", a) for a in w["aliases"].split("|") if a]
            best = (0.0, None, None)
            for kind, n in names:
                wt = toks(n)
                s = len(ct & wt) / len(ct | wt) if ct and wt else 0.0
                if s > best[0]:
                    best = (s, kind, n)
            if best[0] >= 0.75:
                kind = "alias" if best[1] == "alias" else (
                    "exact" if c["full_name"].lower() == best[2].lower() else "normalized")
                status = "SUPPRESSED" if (c["customer_id"], lid) in fps else "OPEN"
                alerts.append([c["customer_id"], lid, w["program"], f"{best[0]:.4f}", kind, status])

    # Effective ownership = product of percentages along each chain from a listed party.
    edges = {}
    for r in _read(d / "ownership.csv"):
        edges.setdefault(r["owner_id"], []).append((r["owned_id"], float(r["percent"]) / 100))
    stake = {}
    for lid in active:
        stack = [(lid, 1.0, 0)]
        while stack:
            node, share, depth = stack.pop()
            for child, p in edges.get(node, []):
                if depth < 5:
                    stake.setdefault(child, {}).setdefault(lid, 0.0)
                    stake[child][lid] += share * p
                    stack.append((child, share * p, depth + 1))
    for cid, owners in stake.items():
        total = sum(owners.values())
        if total >= 0.5:
            alerts.append([cid, "|".join(sorted(owners)), "|".join(sorted({active[o]["program"] for o in owners})),
                           f"{total:.4f}", "ownership", "OPEN"])

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["customer_id", "list_id", "program", "score", "match_type", "status"])
        wr.writerows(sorted(alerts))


if __name__ == "__main__":
    screen(*sys.argv[1:])
