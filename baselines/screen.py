"""Plausible-but-wrong baseline (expected to FAIL the edge-case tests).

A typical first attempt: lowercases, splits on spaces/hyphens, applies the
equivalence table and token Jaccard, but
  - ignores the DOB / nationality gates,
  - also flags a hit when the customer name is a substring of a listed name
    with spaces removed (so "Ali" hits "Ali Hassan Mansour", "Benali" hits "Ben Ali"),
  - has no "Abd al-" rule.
"""
import csv
import re
import sys


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def screen(customers_path, watchlist_path, equivalences_path, out_path):
    eq = {}
    for r in _read(equivalences_path):
        eq[r["variant"]] = r["canonical"]

    def toks(n):
        return {eq.get(t, t) for t in re.split(r"[\s\-]+", n.lower()) if t and t not in ("al", "el")}

    hits = {}
    for c in _read(customers_path):
        ct = toks(c["full_name"])
        joined = c["full_name"].lower().replace(" ", "")
        for w in _read(watchlist_path):
            names = [("primary", w["primary_name"])] + [("alias", a) for a in w["aliases"].split("|") if a]
            best = (0.0, None, None)
            for kind, n in names:
                wt = toks(n)
                s = len(ct & wt) / len(ct | wt) if ct and wt else 0.0
                if joined in n.lower().replace(" ", ""):
                    s = max(s, 1.0)
                if s > best[0]:
                    best = (s, kind, n)
            if best[0] >= 0.75:
                kind = "alias" if best[1] == "alias" else (
                    "exact" if c["full_name"].lower() == best[2].lower() else "normalized")
                hits[(c["customer_id"], w["list_id"])] = (best[0], kind)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["customer_id", "list_id", "score", "match_type"])
        for k in sorted(hits):
            wr.writerow([k[0], k[1], f"{hits[k][0]:.4f}", hits[k][1]])


if __name__ == "__main__":
    screen(*sys.argv[1:])
