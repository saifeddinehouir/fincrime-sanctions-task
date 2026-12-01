"""Verifier for the sanctions-screening task.

The solution under test is loaded from $SOLUTION_DIR/screen.py (default: app/).
Run against the reference with:  SOLUTION_DIR=solution pytest -q
"""
import csv
import importlib.util
import os
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SOLUTION_DIR = ROOT / os.environ.get("SOLUTION_DIR", "app")
DATA = ROOT / "data"
AS_OF = "2026-12-01"
HEADER = ["customer_id", "list_id", "program", "score", "match_type", "status"]
EVENT_COLS = ["event_id", "effective_date", "action", "list_id", "program", "type",
              "primary_name", "aliases", "dob", "nationality", "id_numbers"]
PROGRAMS = [("FCL-FIN", "0.75"), ("FCL-TERR", "0.6"), ("FCL-PROLIF", "0.8")]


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


def person(cid, name, dob, nat, id_number=""):
    return (cid, "individual", name, dob, nat, id_number)


def company(cid, name, nat, id_number=""):
    return (cid, "entity", name, "", nat, id_number)


def entry(lid, name, aliases="", dob="", nat="", program="FCL-FIN", ids="", type="individual",
          date="2024-01-10", action="ADD"):
    return dict(effective_date=date, action=action, list_id=lid, program=program, type=type,
                primary_name=name, aliases=aliases, dob=dob, nationality=nat, id_numbers=ids)


def removal(lid, date):
    return dict(effective_date=date, action="REMOVE", list_id=lid)


def run(tmp_path, customers, events, ownership=(), dispositions=(), as_of=AS_OF):
    """events: dicts from entry()/removal(); event_id is assigned in list order unless given."""
    d = tmp_path / "in"
    d.mkdir()
    rows = [[e.get("event_id", f"E{i:05d}")] + [e.get(k, "") for k in EVENT_COLS[1:]]
            for i, e in enumerate(events, 1)]
    _write(d / "list_events.csv", EVENT_COLS, rows)
    _write(d / "customers.csv", ["customer_id", "type", "full_name", "dob", "nationality", "id_number"], customers)
    _write(d / "ownership.csv", ["owner_id", "owned_id", "percent"], ownership)
    _write(d / "dispositions.csv", ["customer_id", "list_id", "decision", "decided_on"], dispositions)
    _write(d / "programs.csv", ["program", "threshold"], PROGRAMS)
    shutil.copy(DATA / "equivalences.csv", d / "equivalences.csv")
    out = tmp_path / "alerts.csv"
    screen(str(d), as_of, str(out))
    with open(out, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == HEADER
    return [tuple(r) for r in rows[1:]]


def hit(cid, lid, score="1.0000", mtype="normalized", program="FCL-FIN", status="OPEN"):
    return (cid, lid, program, score, mtype, status)


DOB = "1980-05-17"
ENTRY = entry("FCL-9001", "Mohamed Youssef Al-Tazani", dob=DOB, nat="MA")


# --- Name normalization and matching ------------------------------------------------

def test_exact_match(tmp_path):
    out = run(tmp_path, [person("C1", "Mohamed Youssef Al-Tazani", DOB, "MA")], [ENTRY])
    assert out == [hit("C1", "FCL-9001", mtype="exact")]


def test_spelling_variants_via_equivalence_table(tmp_path):
    out = run(tmp_path, [person("C1", "Muhammad Yusuf Al-Tazani", DOB, "MA")], [ENTRY])
    assert out == [hit("C1", "FCL-9001")]


def test_article_prefix_ignored(tmp_path):
    out = run(tmp_path, [person("C1", "Mohammed Youcef Tazani", DOB, "MA"),
                         person("C2", "Mohamed Youssef el-Tazani", DOB, "MA")], [ENTRY])
    assert out == [hit("C1", "FCL-9001"), hit("C2", "FCL-9001")]


@pytest.mark.parametrize("name", ["Abdelkader Rachid Zemouri", "Abd al-Qadir Rashid Zemouri",
                                  "Abdul Kadir Rachid Zemouri", "Abd el Kader Rashid Zemouri"])
def test_abd_compound_forms(tmp_path, name):
    e = entry("FCL-9002", "Abd al-Qadir Rachid Zemouri")
    out = run(tmp_path, [person("C1", name, DOB, "DZ")], [e])
    assert [(r[0], r[1], r[3]) for r in out] == [("C1", "FCL-9002", "1.0000")]


def test_token_order_independent(tmp_path):
    out = run(tmp_path, [person("C1", "Tazani Mohamed Youssef", DOB, "MA")], [ENTRY])
    assert out == [hit("C1", "FCL-9001")]


def test_alias_match_reports_alias(tmp_path):
    e = entry("FCL-9003", "Khaled Omar Kiriane", aliases="Abu Hassan Kiriane|Kiriane Khaled", dob="1975")
    out = run(tmp_path, [person("C1", "Abu Hasan Kiriane", "1975-11-02", "JO")], [e])
    assert out == [hit("C1", "FCL-9003", mtype="alias")]


def test_diacritics_and_apostrophes(tmp_path):
    e = entry("FCL-9007", "Said Omar Haddadi")
    out = run(tmp_path, [person("C1", "Sa'id ʿUmar Haddâdi", DOB, "EG"),
                         person("C2", "Sa’ïd Omar Al-Ḥaddādi", DOB, "EG")], [e])
    # NFKD strips the marks; apostrophes are deleted, not turned into spaces ("sa id").
    assert out == [hit("C1", "FCL-9007"), hit("C2", "FCL-9007")]


@pytest.mark.parametrize("name", ["Abdoul Rahmane Mostafa Kabouane", "Abdoulrahman Mustafa Kabouane",
                                  "Abd ul-Rahman Mostafa Kabouane"])
def test_abd_rule_abdoul_and_ul(tmp_path, name):
    e = entry("FCL-9008", "Abd al-Rahman Mostafa Kabouane")
    out = run(tmp_path, [person("C1", name, DOB, "DZ")], [e])
    assert out == [hit("C1", "FCL-9008")]


def test_abd_prefix_split_needs_three_letters(tmp_path):
    watch = [entry("FCL-9009", "Abdallah Karim Ramzi"),  # abdal + "lah" -> split
             entry("FCL-9010", "Abdalla Karim Ramzi")]   # abdal + "la"  -> one token
    out = run(tmp_path, [person("C1", "Abdel Lah Karim Ramzi", DOB, "LB"),
                         person("C2", "Abdul La Karim Ramzi", DOB, "LB")], watch)
    assert out == [hit("C1", "FCL-9009")]


def test_joined_tokens_are_not_split(tmp_path):
    e = entry("FCL-9006", "Karim Ben Ali")
    out = run(tmp_path, [person("C1", "Karim Benali", DOB, "TN"), person("C2", "Kareem Ibn Ali", DOB, "TN")], [e])
    assert out == [hit("C2", "FCL-9006")]


def test_tie_between_primary_and_alias_goes_to_primary(tmp_path):
    e = entry("FCL-9011", "Khaled Omar Kiriane", aliases="Kiriane Khaled Omar")
    out = run(tmp_path, [person("C1", "Khaled Omar Kiriane", DOB, "JO"),
                         person("C2", "Omar Khaled Kiriane", DOB, "JO")], [e])
    assert out == [hit("C1", "FCL-9011", mtype="exact"), hit("C2", "FCL-9011")]


def test_exact_ignores_case_and_spacing(tmp_path):
    out = run(tmp_path, [person("C1", "  mohamed   YOUSSEF al-tazani ", DOB, "MA")], [ENTRY])
    assert out == [hit("C1", "FCL-9001", mtype="exact")]


def test_no_alerts_still_writes_header(tmp_path):
    assert run(tmp_path, [person("C1", "Nour Fatima Zeraine", DOB, "MA")], [ENTRY]) == []


# --- Gates and thresholds --------------------------------------------------------------

def test_dob_and_nationality_gates(tmp_path):
    customers = [
        person("C1", "Mohamed Youssef Al-Tazani", "1987-05-17", "MA"),  # wrong DOB -> no hit
        person("C2", "Mohamed Youssef Al-Tazani", DOB, "TN"),           # wrong nationality -> no hit
        person("C3", "Mohamed Youssef Al-Tazani", "1980-01-01", ""),    # year-only DOB, empty nat -> hit
        person("C4", "Mohamed Youssef Al-Tazani", "1980-02-02", "ma"),  # nationality ignores case -> hit
    ]
    watch = [ENTRY, entry("FCL-9004", "Mohamed Youssef Al-Tazani", dob="1980", nat="MA")]
    out = run(tmp_path, customers, watch)
    assert out == [hit("C3", "FCL-9004", mtype="exact"), hit("C4", "FCL-9004", mtype="exact")]


def test_partial_name_below_threshold(tmp_path):
    e = entry("FCL-9005", "Ali Hassan Mansour")
    out = run(tmp_path, [person("C1", "Ali", DOB, "MA"), person("C2", "Hassan Mansour", DOB, "MA"),
                         person("C3", "Ali Hassan Mansour Ramzi", DOB, "MA")], [e])
    # 1/3 and 2/3 are below 0.75; 3/4 is exactly at the threshold and is a hit.
    assert out == [hit("C3", "FCL-9005", score="0.7500")]


def test_program_thresholds(tmp_path):
    watch = [entry("FCL-9101", "Ali Hassan Mansour", program="FCL-TERR"),           # 0.6
             entry("FCL-9102", "Omar Said Nedali Ramzi", program="FCL-PROLIF"),     # 0.8
             entry("FCL-9103", "Jamal Nour Kebiri", program="FCL-UNKNOWN")]         # default 0.75
    customers = [person("C1", "Hassan Mansour", DOB, "MA"),               # 2/3 under TERR -> hit
                 person("C2", "Omar Said Nedali", DOB, "MA"),             # 3/4 under PROLIF -> no hit
                 person("C3", "Omar Said Nedali Ramzi Tazi", DOB, "MA"),  # 4/5 under PROLIF -> hit
                 person("C4", "Jamal Nour", DOB, "MA"),                   # 2/3 under default -> no hit
                 person("C5", "Jamal Nour Kebiri Tazi", DOB, "MA")]       # 3/4 under default -> hit
    out = run(tmp_path, customers, watch)
    assert out == [hit("C1", "FCL-9101", score="0.6667", program="FCL-TERR"),
                   hit("C3", "FCL-9102", score="0.8000", program="FCL-PROLIF"),
                   hit("C5", "FCL-9103", score="0.7500", program="FCL-UNKNOWN")]


# --- Entities and identifiers ------------------------------------------------------------

def test_entity_legal_forms_and_type_gate(tmp_path):
    watch = [entry("FCL-9201", "Al-Kasani Trading SARL", aliases="Kasani Shipping", type="entity", nat="EG"),
             entry("FCL-9202", "Ramzi Trading", nat="EG")]  # an individual with a company-like name
    customers = [company("C1", "Kasani Trading LLC", "EG"),     # legal forms dropped -> 1.0
                 company("C2", "El-Kasani Trading", "EG"),      # no legal form at all -> 1.0
                 company("C3", "Kasani Shipping Ltd", "EG"),    # alias
                 person("C4", "Kasani Trading", DOB, "EG"),     # individual vs entity entry -> never compared
                 company("C5", "Ramzi Trading Co", "EG"),       # entity vs individual entry -> never compared
                 person("C6", "Ramzi Trading Sa", DOB, "EG")]   # legal forms are kept for individuals: 2/3
    out = run(tmp_path, customers, watch)
    assert out == [hit("C1", "FCL-9201"), hit("C2", "FCL-9201"), hit("C3", "FCL-9201", mtype="alias")]


def test_identifier_match_overrides_name_and_gates(tmp_path):
    e = entry("FCL-9301", "Mohamed Youssef Al-Tazani", dob=DOB, nat="MA", ids="P1234567|P7654321")
    customers = [person("C1", "Youssef Tazani", "1991-01-01", "TN", "p-765 4321"),  # same passport, typed loosely
                 person("C2", "Nour Fatima Zeraine", "1991-01-01", "TN", "P1234567")]
    out = run(tmp_path, customers, [e])
    assert out == [hit("C1", "FCL-9301", score="0.6667", mtype="id"),
                   hit("C2", "FCL-9301", score="0.0000", mtype="id")]


def test_identifier_conflict_requires_perfect_name(tmp_path):
    e = entry("FCL-9302", "Ali Hassan Mansour", ids="P1234567")
    customers = [person("C1", "Ali Hassan Mansour", DOB, "MA", "P9999999"),        # conflict, 1.0 -> hit
                 person("C2", "Ali Hassan Mansour Ramzi", DOB, "MA", "P9999999"),  # conflict, 0.75 -> no hit
                 person("C3", "Ali Hassan Mansour Ramzi", DOB, "MA")]              # no ID on file -> 0.75 hit
    out = run(tmp_path, customers, [e])
    assert out == [hit("C1", "FCL-9302", mtype="exact"), hit("C3", "FCL-9302", score="0.7500")]


# --- List history ------------------------------------------------------------------------

def test_list_state_as_of_screening_date(tmp_path):
    name = "Mohamed Youssef Al-Tazani"
    events = [
        entry("FCL-9401", name, date="2024-01-10"), removal("FCL-9401", "2025-03-01"),  # delisted
        entry("FCL-9402", name, date="2024-01-10"), removal("FCL-9402", "2027-01-01"),  # removal not yet effective
        entry("FCL-9403", name, date="2027-01-01"),                                     # listed in the future
        entry("FCL-9404", name, date="2024-01-10"), removal("FCL-9404", "2025-03-01"),
        entry("FCL-9404", name, date="2026-06-01"),                                     # relisted
        entry("FCL-9405", name, dob="1970-01-01", date="2024-01-10"),
        entry("FCL-9405", name, dob=DOB, date="2026-12-01", action="AMEND"),            # effective on as_of
        entry("FCL-9406", name, dob=DOB, date="2024-01-10"),
        entry("FCL-9406", name, dob="1970-01-01", date="2026-12-02", action="AMEND"),   # amended after as_of
    ]
    out = run(tmp_path, [person("C1", name, DOB, "MA")], events)
    assert [r[1] for r in out] == ["FCL-9402", "FCL-9404", "FCL-9405", "FCL-9406"]


def test_same_day_events_apply_in_event_id_order(tmp_path):
    name = "Mohamed Youssef Al-Tazani"
    events = [  # rows are out of order in the file; event_id decides within a day
        dict(entry("FCL-9411", name, date="2025-05-05"), event_id="E00002"),
        dict(removal("FCL-9411", "2025-05-05"), event_id="E00001"),
        dict(removal("FCL-9412", "2025-05-05"), event_id="E00004"),
        dict(entry("FCL-9412", name, date="2025-05-05"), event_id="E00003"),
    ]
    out = run(tmp_path, [person("C1", name, DOB, "MA")], events)
    assert [r[1] for r in out] == ["FCL-9411"]


def test_false_positive_suppression_until_entry_changes(tmp_path):
    name = "Mohamed Youssef Al-Tazani"
    events = [entry("FCL-9501", name, date="2024-01-10"),
              entry("FCL-9502", name, date="2024-01-10"),
              entry("FCL-9502", name, aliases="Abu Omar Tazani", date="2025-06-01", action="AMEND"),
              entry("FCL-9503", name, date="2024-01-10"),
              entry("FCL-9504", name, date="2024-01-10", ids="P1234567")]
    dispositions = [("C1", "FCL-9501", "FALSE_POSITIVE", "2024-01-10"),  # same day as last change -> suppressed
                    ("C1", "FCL-9502", "FALSE_POSITIVE", "2025-01-01"),  # entry amended later -> re-alert
                    ("C1", "FCL-9503", "ESCALATED", "2025-01-01"),       # not a false positive
                    ("C1", "FCL-9504", "FALSE_POSITIVE", "2026-01-01"),  # identifier hits are never suppressed
                    ("C2", "FCL-9501", "FALSE_POSITIVE", "2023-01-01"),
                    ("C2", "FCL-9501", "FALSE_POSITIVE", "2025-01-01")]  # latest decision counts
    customers = [person("C1", name, DOB, "MA", "P1234567"), person("C2", name, DOB, "MA")]
    out = run(tmp_path, customers, events, dispositions=dispositions)
    assert out == [hit("C1", "FCL-9501", mtype="exact", status="SUPPRESSED"),
                   hit("C1", "FCL-9502", mtype="exact"),
                   hit("C1", "FCL-9503", mtype="exact"),
                   hit("C1", "FCL-9504", mtype="id"),
                   hit("C2", "FCL-9501", mtype="exact", status="SUPPRESSED"),
                   hit("C2", "FCL-9502", mtype="exact"),
                   hit("C2", "FCL-9503", mtype="exact"),
                   hit("C2", "FCL-9504", mtype="exact")]


# --- Ownership (50% rule) ---------------------------------------------------------------

OWNERS = [entry("FCL-9601", "Zakaria Nour Benhima", program="FCL-FIN", date="2024-01-10"),
          entry("FCL-9602", "Ilyas Omar Tadlaoui", program="FCL-TERR", date="2024-01-10"),
          entry("FCL-9603", "Driss Said Kettani", program="FCL-FIN", date="2024-01-10"),
          removal("FCL-9603", "2025-01-01")]
FIRMS = [company(f"F{i}", f"Firm{chr(64 + i)} Trading SARL", "MA") for i in range(1, 9)]


def own(*rows):
    return [(o, t, p) for o, t, p in rows]


def test_ownership_direct_and_aggregated(tmp_path):
    ownership = own(("FCL-9601", "F1", "50"),                            # exactly 50% -> blocked
                    ("FCL-9601", "F2", "49.99"),                         # just below
                    ("FCL-9601", "F3", "30"), ("FCL-9602", "F3", "20.5"),  # aggregated
                    ("FCL-9603", "F4", "100"),                           # owner delisted
                    ("F5", "F2", "30"))                                  # unlisted co-owner adds nothing
    out = run(tmp_path, FIRMS, OWNERS, ownership=ownership)
    assert out == [hit("F1", "FCL-9601", "0.5000", "ownership"),
                   hit("F3", "FCL-9601|FCL-9602", "0.5050", "ownership", program="FCL-FIN|FCL-TERR")]


def test_ownership_chains_are_not_multiplied(tmp_path):
    # Rows are listed bottom-up on purpose: a single pass in file order misses the chain.
    ownership = own(("F2", "F5", "50"),                              # two levels down
                    ("F1", "F2", "60"), ("FCL-9601", "F1", "60"),   # F2: 60% held by blocked F1 (not 36%)
                    ("F1", "F3", "40"),                              # 40% -> not blocked
                    ("FCL-9602", "F4", "30"), ("F1", "F4", "25"))    # direct + via blocked company
    out = run(tmp_path, FIRMS, OWNERS, ownership=ownership)
    assert out == [hit("F1", "FCL-9601", "0.6000", "ownership"),
                   hit("F2", "FCL-9601", "0.6000", "ownership"),
                   hit("F4", "FCL-9601|FCL-9602", "0.5500", "ownership", program="FCL-FIN|FCL-TERR"),
                   hit("F5", "FCL-9601", "0.5000", "ownership")]


def test_ownership_cycles_terminate(tmp_path):
    ownership = own(("FCL-9601", "F1", "50"), ("F1", "F2", "50"), ("F2", "F1", "10"),
                    ("F3", "F4", "60"), ("F4", "F3", "60"))  # cycle with no listed party
    out = run(tmp_path, FIRMS, OWNERS, ownership=ownership)
    assert out == [hit("F1", "FCL-9601", "0.6000", "ownership"), hit("F2", "FCL-9601", "0.5000", "ownership")]


def test_ownership_uses_list_state_as_of(tmp_path):
    events = OWNERS + [removal("FCL-9601", "2027-01-01"), entry("FCL-9604", "Hamza Ali Berrada", date="2027-01-01")]
    ownership = own(("FCL-9601", "F1", "75"), ("FCL-9604", "F2", "75"))
    out = run(tmp_path, FIRMS, events, ownership=ownership)
    assert out == [hit("F1", "FCL-9601", "0.7500", "ownership")]


# --- Full dataset ------------------------------------------------------------------------

def test_full_dataset_matches_golden_output(tmp_path):
    o = tmp_path / "alerts.csv"
    screen(str(DATA), AS_OF, str(o))
    got = o.read_text(encoding="utf-8").splitlines()
    expected = (ROOT / "tests" / "fixtures" / "expected_alerts.csv").read_text(encoding="utf-8").splitlines()
    assert got[0] == ",".join(HEADER)
    assert got == expected
