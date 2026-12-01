"""Reference solution: sanctions name screening with Arabic transliteration variants.

Usage: python screen.py customers.csv watchlist.csv equivalences.csv hits.csv
All data in this task is fictional.
"""
import csv
import sys
import unicodedata

THRESHOLD = 0.75
APOSTROPHES = "'’‘`ʿʾ"
ABD_PREFIXES = ("abdoul", "abdel", "abdal", "abdul")  # longest first
ARTICLES = {"al", "el", "ul"}
OUT_HEADER = ["customer_id", "list_id", "score", "match_type"]


def load_equivalences(path):
    mapping = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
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


def normalize(name, equivalences):
    tokens = _abd_rule(_base_tokens(name))
    tokens = [t for t in tokens if t not in ARTICLES]
    return frozenset(equivalences.get(t, t) for t in tokens)


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def lite(name):
    return " ".join(name.lower().split())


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


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def screen(customers_path, watchlist_path, equivalences_path, out_path):
    eq = load_equivalences(equivalences_path)
    entries = []
    for w in _read(watchlist_path):
        names = [("primary", w["primary_name"])]
        names += [("alias", a) for a in w.get("aliases", "").split("|") if a.strip()]
        entries.append((w, [(kind, raw, normalize(raw, eq)) for kind, raw in names]))

    hits = {}
    for c in _read(customers_path):
        ctoks = normalize(c["full_name"], eq)
        for w, names in entries:
            if not dob_compatible(c["dob"], w["dob"]):
                continue
            if not nationality_compatible(c["nationality"], w["nationality"]):
                continue
            best_score, best_kind, best_raw = 0.0, None, None
            for kind, raw, toks in names:  # primary first: wins ties
                s = jaccard(ctoks, toks)
                if s > best_score:
                    best_score, best_kind, best_raw = s, kind, raw
            if best_score >= THRESHOLD:
                if best_kind == "alias":
                    mtype = "alias"
                elif lite(c["full_name"]) == lite(best_raw):
                    mtype = "exact"
                else:
                    mtype = "normalized"
                hits[(c["customer_id"], w["list_id"])] = (best_score, mtype)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(OUT_HEADER)
        for (cid, lid) in sorted(hits):
            score, mtype = hits[(cid, lid)]
            wr.writerow([cid, lid, f"{score:.4f}", mtype])


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    screen(*sys.argv[1:])
