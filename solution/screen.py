"""Reference solution: sanctions screening engine with Arabic transliteration variants,
list history, program thresholds, identifiers, false-positive memory and the 50% ownership rule.

Usage: python screen.py <input_dir> <as_of YYYY-MM-DD> <alerts.csv>
All data in this task is fictional.
"""
import csv
import sys
import unicodedata
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

DEFAULT_THRESHOLD = "0.75"
OWNERSHIP_THRESHOLD = Decimal(50)
APOSTROPHES = "'’‘`ʿʾ"
ABD_PREFIXES = ("abdoul", "abdel", "abdal", "abdul")  # longest first
ARTICLES = {"al", "el", "ul"}
LEGAL_FORMS = {"sarl", "sa", "sas", "llc", "ltd", "limited", "inc", "corp", "co", "plc", "gmbh", "fze", "fzco"}
NAME_MATCH_TYPES = {"exact", "normalized", "alias"}
OUT_HEADER = ["customer_id", "list_id", "program", "score", "match_type", "status"]


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# --- Names ----------------------------------------------------------------------

def load_equivalences(path):
    mapping = {}
    for row in _read(path):
        canon = row["canonical"].strip().lower()
        mapping[canon] = canon
        mapping[row["variant"].strip().lower()] = canon
    return mapping


def _base_tokens(name):
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    for a in APOSTROPHES:
        s = s.replace(a, "")
    s = "".join(c if "a" <= c <= "z" else " " for c in s)
    return s.split()


def _abd_rule(tokens):
    out, i = [], 0
    while i < len(tokens):
        t = tokens[i]
        if t == "abd":
            out.append("abdul")
            if i + 1 < len(tokens) and tokens[i + 1] in ARTICLES:
                i += 1
        elif t in ABD_PREFIXES:
            out.append("abdul")
        else:
            for p in ABD_PREFIXES:
                if t.startswith(p) and len(t) - len(p) >= 3:
                    out.extend(["abdul", t[len(p):]])
                    break
            else:
                out.append(t)
        i += 1
    return out


def normalize(name, equivalences, entity=False):
    tokens = _abd_rule(_base_tokens(name))
    tokens = [t for t in tokens if t not in ARTICLES]
    if entity:
        tokens = [t for t in tokens if t not in LEGAL_FORMS]
    return frozenset(equivalences.get(t, t) for t in tokens)


def jaccard(a, b):
    if not a or not b:
        return Fraction(0)
    return Fraction(len(a & b), len(a | b))


def lite(name):
    return " ".join(name.lower().split())


# --- Identifiers and gates --------------------------------------------------------

def normalize_id(s):
    return "".join(c for c in s.upper() if "A" <= c <= "Z" or "0" <= c <= "9")


def split_ids(s):
    return {i for i in (normalize_id(x) for x in s.split("|")) if i}


def dob_compatible(customer_dob, list_dob):
    list_dob = list_dob.strip()
    if not list_dob:
        return True
    if len(list_dob) == 4:
        return customer_dob.strip()[:4] == list_dob
    return customer_dob.strip() == list_dob


def nationality_compatible(a, b):
    a, b = a.strip().upper(), b.strip().upper()
    return not a or not b or a == b


# --- List history -----------------------------------------------------------------

def active_list(path, as_of):
    """Replays ADD/AMEND/REMOVE events effective on or before as_of."""
    events = sorted(_read(path), key=lambda e: (e["effective_date"], e["event_id"]))
    active = {}
    for e in events:
        if e["effective_date"] > as_of:
            break
        if e["action"] == "REMOVE":
            active.pop(e["list_id"], None)
        else:  # ADD or AMEND: the event carries the full record
            active[e["list_id"]] = {**e, "last_changed": e["effective_date"]}
    return active


# --- Ownership ----------------------------------------------------------------------

def ownership_alerts(rows, active, entity_ids):
    owners_of = defaultdict(list)
    for r in rows:
        owners_of[r["owned_id"]].append((r["owner_id"], Decimal(r["percent"])))

    blocked = set(active)
    changed = True
    while changed:  # fixpoint: a blocked company can block the companies it owns
        changed = False
        for owned, owners in owners_of.items():
            if owned in blocked or owned not in entity_ids:
                continue
            if sum(p for o, p in owners if o in blocked) >= OWNERSHIP_THRESHOLD:
                blocked.add(owned)
                changed = True

    alerts = []
    for cid in sorted(blocked - set(active)):
        share = sum(p for o, p in owners_of[cid] if o in blocked)
        sources, seen, stack = set(), {cid}, [cid]
        while stack:
            for owner, _ in owners_of[stack.pop()]:
                if owner in active:
                    sources.add(owner)
                elif owner in blocked and owner not in seen:
                    seen.add(owner)
                    stack.append(owner)
        alerts.append([cid, "|".join(sorted(sources)),
                       "|".join(sorted({active[s]["program"] for s in sources})),
                       str((share / 100).quantize(Decimal("0.0001"))), "ownership", "OPEN"])
    return alerts


# --- Screening ------------------------------------------------------------------------

def screen(input_dir, as_of, out_path):
    d = Path(input_dir)
    eq = load_equivalences(d / "equivalences.csv")
    thresholds = {r["program"]: Fraction(r["threshold"]) for r in _read(d / "programs.csv")}
    active = active_list(d / "list_events.csv", as_of)
    customers = _read(d / "customers.csv")

    dispositions = {}
    for r in _read(d / "dispositions.csv"):
        if r["decision"] == "FALSE_POSITIVE":
            key = (r["customer_id"], r["list_id"])
            dispositions[key] = max(dispositions.get(key, ""), r["decided_on"])

    entries = []
    for lid, w in active.items():
        entity = w["type"] == "entity"
        names = [("primary", w["primary_name"])]
        names += [("alias", a) for a in w["aliases"].split("|") if a.strip()]
        entries.append((lid, w, split_ids(w["id_numbers"]),
                        [(kind, raw, normalize(raw, eq, entity)) for kind, raw in names]))

    alerts = []
    for c in customers:
        cid, ctype = c["customer_id"], c["type"]
        ctoks = normalize(c["full_name"], eq, ctype == "entity")
        cnum = normalize_id(c["id_number"])
        for lid, w, ids, names in entries:
            if w["type"] != ctype:
                continue
            best, best_kind, best_raw = Fraction(0), None, None
            for kind, raw, toks in names:  # primary first: wins ties
                s = jaccard(ctoks, toks)
                if s > best:
                    best, best_kind, best_raw = s, kind, raw
            if cnum and cnum in ids:
                mtype = "id"
            else:
                if not dob_compatible(c["dob"], w["dob"]):
                    continue
                if not nationality_compatible(c["nationality"], w["nationality"]):
                    continue
                if cnum and ids:  # both sides identified, and the identifiers differ
                    threshold = Fraction(1)
                else:
                    threshold = thresholds.get(w["program"], Fraction(DEFAULT_THRESHOLD))
                if best < threshold:
                    continue
                if best_kind == "alias":
                    mtype = "alias"
                elif lite(c["full_name"]) == lite(best_raw):
                    mtype = "exact"
                else:
                    mtype = "normalized"
            status = "OPEN"
            if mtype in NAME_MATCH_TYPES and dispositions.get((cid, lid), "") >= w["last_changed"]:
                status = "SUPPRESSED"
            alerts.append([cid, lid, w["program"], f"{float(best):.4f}", mtype, status])

    entity_ids = {c["customer_id"] for c in customers if c["type"] == "entity"}
    alerts += ownership_alerts(_read(d / "ownership.csv"), active, entity_ids)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(OUT_HEADER)
        wr.writerows(sorted(alerts, key=lambda a: (a[0], a[1], a[4])))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    screen(*sys.argv[1:])
