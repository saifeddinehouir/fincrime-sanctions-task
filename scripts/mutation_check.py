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
    "no_nfkd": ('s = unicodedata.normalize("NFKD", name)', "s = name"),
    "apostrophe_to_space": ('s = s.replace(a, "")', 's = s.replace(a, " ")'),
    "no_abd_rule": ("tokens = _abd_rule(_base_tokens(name))", "tokens = _base_tokens(name)"),
    "abd_split_min_2": ("len(t) - len(p) >= 3", "len(t) - len(p) >= 2"),
    "no_abdoul": ('ABD_PREFIXES = ("abdoul", "abdel", "abdal", "abdul")',
                  'ABD_PREFIXES = ("abdel", "abdal", "abdul")'),
    "no_ul_article": ('ARTICLES = {"al", "el", "ul"}', 'ARTICLES = {"al", "el"}'),
    "no_equivalences": ("return frozenset(equivalences.get(t, t) for t in tokens)",
                        "return frozenset(tokens)"),
    "threshold_strict": ("if best_score >= THRESHOLD:", "if best_score > THRESHOLD:"),
    "alias_wins_tie": ("if s > best_score:", "if s >= best_score:"),
    "no_dob_gate": ("if not dob_compatible(c[\"dob\"], w[\"dob\"]):", "if False:"),
    "dob_year_ignored": ("return customer_dob.strip()[:4] == list_dob", "return True"),
    "no_nationality_gate": ('if not nationality_compatible(c["nationality"], w["nationality"]):',
                            "if False:"),
    "exact_no_collapse": ('return " ".join(name.lower().split())', "return name.lower()"),
    "no_header_when_empty": ("wr.writerow(OUT_HEADER)", "wr.writerow(OUT_HEADER) if hits else None"),
    "score_2_decimals": ('f"{score:.4f}"', 'f"{score:.2f}"'),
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
