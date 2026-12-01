"""Checks that the verifier enforces every rule in the spec.

Each mutant breaks one rule of the reference solution. The test suite must fail
on every mutant; a surviving mutant is a spec rule that no test grades.
Exit code 1 if any mutant survives.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "solution" / "screen.py"

MUTANTS = {  # name: (original, replacement)
    # names
    "no_nfkd": ('s = unicodedata.normalize("NFKD", name)', "s = name"),
    "apostrophe_to_space": ('s = s.replace(a, "")', 's = s.replace(a, " ")'),
    "no_abd_rule": ("tokens = _abd_rule(_base_tokens(name))", "tokens = _base_tokens(name)"),
    "abd_split_min_2": ("len(t) - len(p) >= 3", "len(t) - len(p) >= 2"),
    "no_abdoul": ('ABD_PREFIXES = ("abdoul", "abdel", "abdal", "abdul")',
                  'ABD_PREFIXES = ("abdel", "abdal", "abdul")'),
    "no_ul_article": ('ARTICLES = {"al", "el", "ul"}', 'ARTICLES = {"al", "el"}'),
    "no_equivalences": ("return frozenset(equivalences.get(t, t) for t in tokens)", "return frozenset(tokens)"),
    "alias_wins_tie": ("if s > best:", "if s >= best:"),
    "exact_no_collapse": ('return " ".join(name.lower().split())', "return name.lower()"),
    # entities and identifiers
    "no_legal_forms": ("tokens = [t for t in tokens if t not in LEGAL_FORMS]", "pass"),
    "legal_forms_for_all": ("if entity:", "if True:"),
    "no_type_gate": ('if w["type"] != ctype:', "if False:"),
    "raw_identifiers": ('return "".join(c for c in s.upper() if "A" <= c <= "Z" or "0" <= c <= "9")',
                        "return s.strip()"),
    "no_identifier_hit": ("if cnum and cnum in ids:", "if False:"),
    "no_identifier_conflict": ("if cnum and ids:", "if False:"),
    # gates and thresholds
    "threshold_strict": ("if best < threshold:", "if best <= threshold:"),
    "single_threshold": ('threshold = thresholds.get(w["program"], Fraction(DEFAULT_THRESHOLD))',
                         "threshold = Fraction(DEFAULT_THRESHOLD)"),
    "unknown_program_skipped": ('threshold = thresholds.get(w["program"], Fraction(DEFAULT_THRESHOLD))',
                                'threshold = thresholds.get(w["program"], Fraction(2))'),
    "no_dob_gate": ('if not dob_compatible(c["dob"], w["dob"]):', "if False:"),
    "dob_year_ignored": ("return customer_dob.strip()[:4] == list_dob", "return True"),
    "no_nationality_gate": ('if not nationality_compatible(c["nationality"], w["nationality"]):', "if False:"),
    "nationality_case_sensitive": ("a, b = a.strip().upper(), b.strip().upper()", "a, b = a.strip(), b.strip()"),
    # list history
    "ignore_as_of": ('if e["effective_date"] > as_of:', "if False:"),
    "as_of_exclusive": ('if e["effective_date"] > as_of:', 'if e["effective_date"] >= as_of:'),
    "events_in_file_order": ('events = sorted(_read(path), key=lambda e: (e["effective_date"], e["event_id"]))',
                             'events = sorted(_read(path), key=lambda e: e["effective_date"])'),
    "ignore_removals": ('active.pop(e["list_id"], None)', "pass"),
    # dispositions
    "suppress_regardless_of_date": ('dispositions.get((cid, lid), "") >= w["last_changed"]',
                                    "(cid, lid) in dispositions"),
    "any_decision_suppresses": ('if r["decision"] == "FALSE_POSITIVE":', "if True:"),
    "earliest_decision": ('dispositions[key] = max(dispositions.get(key, ""), r["decided_on"])',
                          'dispositions[key] = min(dispositions.get(key, "9"), r["decided_on"])'),
    "suppress_identifier_hits": ("if mtype in NAME_MATCH_TYPES and", "if"),
    # ownership
    "no_ownership": ("alerts += ownership_alerts(", "alerts += 0 * ownership_alerts("),
    "ownership_strict": ("if sum(p for o, p in owners if o in blocked) >= OWNERSHIP_THRESHOLD:",
                         "if sum(p for o, p in owners if o in blocked) > OWNERSHIP_THRESHOLD:"),
    "ownership_direct_only": ("while changed:  # fixpoint", "for _ in range(1):  # fixpoint"),
    "ownership_no_aggregation": ("if sum(p for o, p in owners if o in blocked) >= OWNERSHIP_THRESHOLD:",
                                 "if max([p for o, p in owners if o in blocked] or [0]) >= OWNERSHIP_THRESHOLD:"),
    "ownership_direct_sources": ("elif owner in blocked and owner not in seen:", "elif False:"),
    # output
    "no_header_when_empty": ("wr.writerow(OUT_HEADER)", "wr.writerow(OUT_HEADER) if alerts else None"),
    "score_2_decimals": ('f"{float(best):.4f}"', 'f"{float(best):.2f}"'),
}


def main():
    src = REFERENCE.read_text(encoding="utf-8")
    survivors = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, (old, new) in MUTANTS.items():
            if old not in src:
                sys.exit(f"mutant {name}: pattern not found in reference solution")
            d = Path(tmp) / name
            d.mkdir()
            (d / "screen.py").write_text(src.replace(old, new), encoding="utf-8")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(ROOT / "tests")],
                               env={**os.environ, "SOLUTION_DIR": str(d)}, capture_output=True, text=True)
            status = "killed" if r.returncode else "SURVIVED"
            print(f"{name:22s} {status:9s} {r.stdout.strip().splitlines()[-1]}")
            if not r.returncode:
                survivors.append(name)
    print(f"\n{len(MUTANTS) - len(survivors)}/{len(MUTANTS)} mutants killed")
    sys.exit(1 if survivors else 0)


if __name__ == "__main__":
    main()
