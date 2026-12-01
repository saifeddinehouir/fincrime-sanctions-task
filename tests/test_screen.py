"""Verifier for the sanctions-screening task.

The solution under test is loaded from $SOLUTION_DIR/screen.py (default: app/).
Run against the reference with:  SOLUTION_DIR=solution pytest -q
"""
import csv
import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SOLUTION_DIR = ROOT / os.environ.get("SOLUTION_DIR", "app")
DATA = ROOT / "data"
EQ = DATA / "equivalences.csv"
HEADER = ["customer_id", "list_id", "score", "match_type"]


def _load():
    spec = importlib.util.spec_from_file_location("screen_under_test", SOLUTION_DIR / "screen.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.screen


screen = _load()


def _write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def run(tmp_path, customers, watchlist):
    """customers: [(id, name, dob, nat)], watchlist: [(id, primary, aliases, dob, nat)]"""
    c, w, o = tmp_path / "c.csv", tmp_path / "w.csv", tmp_path / "out.csv"
    _write(c, ["customer_id", "full_name", "dob", "nationality"], customers)
    _write(w, ["list_id", "primary_name", "aliases", "dob", "nationality"], watchlist)
    screen(str(c), str(w), str(EQ), str(o))
    with open(o, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == HEADER
    return [tuple(r) for r in rows[1:]]


DOB = "1980-05-17"
ENTRY = ("FCL-9001", "Mohamed Youssef Al-Tazani", "", DOB, "MA")


def test_exact_match(tmp_path):
    out = run(tmp_path, [("C1", "Mohamed Youssef Al-Tazani", DOB, "MA")], [ENTRY])
    assert out == [("C1", "FCL-9001", "1.0000", "exact")]


def test_spelling_variants_via_equivalence_table(tmp_path):
    out = run(tmp_path, [("C1", "Muhammad Yusuf Al-Tazani", DOB, "MA")], [ENTRY])
    assert out == [("C1", "FCL-9001", "1.0000", "normalized")]


def test_article_prefix_ignored(tmp_path):
    out = run(tmp_path, [("C1", "Mohammed Youcef Tazani", DOB, "MA"),
                         ("C2", "Mohamed Youssef el-Tazani", DOB, "MA")], [ENTRY])
    assert out == [("C1", "FCL-9001", "1.0000", "normalized"),
                   ("C2", "FCL-9001", "1.0000", "normalized")]


@pytest.mark.parametrize("name", ["Abdelkader Rachid Zemouri", "Abd al-Qadir Rashid Zemouri",
                                  "Abdul Kadir Rachid Zemouri", "Abd el Kader Rashid Zemouri"])
def test_abd_compound_forms(tmp_path, name):
    entry = ("FCL-9002", "Abd al-Qadir Rachid Zemouri", "", "", "")
    out = run(tmp_path, [("C1", name, DOB, "DZ")], [entry])
    assert [(r[0], r[1], r[2]) for r in out] == [("C1", "FCL-9002", "1.0000")]


def test_token_order_independent(tmp_path):
    out = run(tmp_path, [("C1", "Tazani Mohamed Youssef", DOB, "MA")], [ENTRY])
    assert out == [("C1", "FCL-9001", "1.0000", "normalized")]


def test_alias_match_reports_alias(tmp_path):
    entry = ("FCL-9003", "Khaled Omar Kiriane", "Abu Hassan Kiriane|Kiriane Khaled", "1975", "")
    out = run(tmp_path, [("C1", "Abu Hasan Kiriane", "1975-11-02", "JO")], [entry])
    assert out == [("C1", "FCL-9003", "1.0000", "alias")]


# --- Edge cases that a naive fuzzy-string solution gets wrong -----------------

def test_dob_and_nationality_gates(tmp_path):
    customers = [
        ("C1", "Mohamed Youssef Al-Tazani", "1987-05-17", "MA"),  # same name, wrong DOB -> no hit
        ("C2", "Mohamed Youssef Al-Tazani", DOB, "TN"),           # wrong nationality -> no hit
        ("C3", "Mohamed Youssef Al-Tazani", "1980-01-01", ""),    # year-only list DOB, empty nat -> hit
    ]
    watch = [ENTRY, ("FCL-9004", "Mohamed Youssef Al-Tazani", "", "1980", "MA")]
    out = run(tmp_path, customers, watch)
    assert out == [("C3", "FCL-9004", "1.0000", "exact")]


def test_partial_name_below_threshold(tmp_path):
    entry = ("FCL-9005", "Ali Hassan Mansour", "", "", "")
    out = run(tmp_path, [("C1", "Ali", DOB, "MA"), ("C2", "Hassan Mansour", DOB, "MA"),
                         ("C3", "Ali Hassan Mansour Ramzi", DOB, "MA")], [entry])
    # 1/3 and 2/3 are below 0.75; 3/4 is exactly at the threshold and is a hit.
    assert out == [("C3", "FCL-9005", "0.7500", "normalized")]


def test_joined_tokens_are_not_split(tmp_path):
    entry = ("FCL-9006", "Karim Ben Ali", "", "", "")
    out = run(tmp_path, [("C1", "Karim Benali", DOB, "TN"), ("C2", "Kareem Ibn Ali", DOB, "TN")], [entry])
    assert out == [("C2", "FCL-9006", "1.0000", "normalized")]


def test_diacritics_and_apostrophes(tmp_path):
    entry = ("FCL-9007", "Said Omar Haddadi", "", "", "")
    out = run(tmp_path, [("C1", "Sa'id ʿUmar Haddâdi", DOB, "EG"),
                         ("C2", "Sa’ïd Omar Al-Ḥaddādi", DOB, "EG")], [entry])
    # NFKD strips the marks; apostrophes are deleted, not turned into spaces ("sa id").
    assert out == [("C1", "FCL-9007", "1.0000", "normalized"),
                   ("C2", "FCL-9007", "1.0000", "normalized")]


@pytest.mark.parametrize("name", ["Abdoul Rahmane Mostafa Kabouane", "Abdoulrahman Mustafa Kabouane",
                                  "Abd ul-Rahman Mostafa Kabouane"])
def test_abd_rule_abdoul_and_ul(tmp_path, name):
    entry = ("FCL-9008", "Abd al-Rahman Mostafa Kabouane", "", "", "")
    out = run(tmp_path, [("C1", name, DOB, "DZ")], [entry])
    assert out == [("C1", "FCL-9008", "1.0000", "normalized")]


def test_abd_prefix_split_needs_three_letters(tmp_path):
    watch = [("FCL-9009", "Abdallah Karim Ramzi", "", "", ""),  # abdal + "lah" -> split
             ("FCL-9010", "Abdalla Karim Ramzi", "", "", "")]   # abdal + "la"  -> one token
    out = run(tmp_path, [("C1", "Abdel Lah Karim Ramzi", DOB, "LB"),
                         ("C2", "Abdul La Karim Ramzi", DOB, "LB")], watch)
    assert out == [("C1", "FCL-9009", "1.0000", "normalized")]


def test_tie_between_primary_and_alias_goes_to_primary(tmp_path):
    entry = ("FCL-9011", "Khaled Omar Kiriane", "Kiriane Khaled Omar", "", "")
    out = run(tmp_path, [("C1", "Khaled Omar Kiriane", DOB, "JO"),
                         ("C2", "Omar Khaled Kiriane", DOB, "JO")], [entry])
    assert out == [("C1", "FCL-9011", "1.0000", "exact"),
                   ("C2", "FCL-9011", "1.0000", "normalized")]


def test_exact_ignores_case_and_spacing(tmp_path):
    out = run(tmp_path, [("C1", "  mohamed   YOUSSEF al-tazani ", DOB, "MA")], [ENTRY])
    assert out == [("C1", "FCL-9001", "1.0000", "exact")]


def test_no_hits_still_writes_header(tmp_path):
    assert run(tmp_path, [("C1", "Nour Fatima Zeraine", DOB, "MA")], [ENTRY]) == []


def test_full_dataset_matches_golden_output(tmp_path):
    o = tmp_path / "hits.csv"
    screen(str(DATA / "customers.csv"), str(DATA / "watchlist.csv"), str(EQ), str(o))
    got = o.read_text(encoding="utf-8").splitlines()
    expected = (ROOT / "tests" / "fixtures" / "expected_hits.csv").read_text(encoding="utf-8").splitlines()
    assert got[0] == ",".join(HEADER)
    assert got == expected
