"""Generates the fictional dataset in data/. Deterministic (fixed seed).

Every person, company, list entry and identifier is invented. Surnames are built
from random syllables so they do not correspond to real listed persons or companies.
"""
import csv
import random
from pathlib import Path

rng = random.Random(20261201)
DATA = Path(__file__).resolve().parent.parent / "data"
AS_OF = "2026-12-01"  # screening date used for the golden output

GIVEN = {
    "mohamed": ["Mohamed", "Mohammed", "Muhammad", "Mohammad"],
    "youssef": ["Youssef", "Yusuf", "Youcef", "Yousef"],
    "hussein": ["Hussein", "Hussain", "Houssine"],
    "rachid": ["Rachid", "Rashid"],
    "said": ["Said", "Saeed"],
    "khaled": ["Khaled", "Khalid"],
    "omar": ["Omar", "Umar"],
    "othman": ["Othman", "Uthman", "Osman"],
    "ahmed": ["Ahmed", "Ahmad"],
    "mostafa": ["Mostafa", "Mustafa", "Moustapha"],
    "karim": ["Karim", "Kareem"],
    "hamid": ["Hamid", "Hameed"],
    "fatima": ["Fatima", "Fatma"],
    "aicha": ["Aicha", "Aisha"],
    "hassan": ["Hassan", "Hasan"],
    "jamal": ["Jamal", "Gamal"],
    "nour": ["Nour", "Noor"],
    "majid": ["Majid", "Majeed"],
}
ABD = {  # forms of "Abd al-X"
    "qadir": ["Abdelkader", "Abd al-Qadir", "Abdul Kadir", "Abd el Kader"],
    "rahman": ["Abdelrahman", "Abd al-Rahman", "Abdul Rahman", "Abdoul Rahmane"],
    "majid": ["Abdelmajid", "Abd al-Majid", "Abdul Majeed"],
    "hamid": ["Abdelhamid", "Abd al-Hamid", "Abdul Hameed"],
}
SYL = ["ta", "mo", "ri", "za", "ka", "lou", "di", "ne", "bou", "fa", "sa", "hi", "ra", "mi", "nou", "ki", "ze", "ga"]
END = ["ni", "ri", "di", "oui", "ane", "ine", "ali", "ouri"]
MALE = [k for k in GIVEN if k not in ("fatima", "aicha", "nour")]
NAT = ["MA", "DZ", "TN", "EG", "JO", "LB", "IQ", ""]
ACTIVITY = ["Trading", "Logistics", "Import Export", "Shipping", "Petroleum", "Exchange", "Construction"]
LEGAL = ["SARL", "LLC", "Ltd", "SA", "FZE", "GmbH", "Inc"]
PROGRAMS = [("FCL-FIN", "0.75"), ("FCL-TERR", "0.6"), ("FCL-PROLIF", "0.8")]


def surname(r):
    return (r.choice(SYL) + r.choice(SYL) + r.choice(END)).capitalize()


def given(r, key=None):
    key = key or r.choice(list(GIVEN))
    return key, r.choice(GIVEN[key])


def dob(r):
    return f"{r.randint(1955, 1999)}-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}"


def day(r, year, last_month=12):
    return f"{year}-{r.randint(1, last_month):02d}-{r.randint(1, 28):02d}"


def program(r):
    return r.choice(["FCL-FIN", "FCL-FIN", "FCL-TERR", "FCL-PROLIF"])


def messy(r, ident):
    """The same identifier, typed the way a customer onboarding form might hold it."""
    s = ident.replace("-", "")
    return r.choice([s.lower(), f"{s[:3]}-{s[3:]}", f"{s[:4]} {s[4:]}"])


def main():
    surnames = set()
    while len(surnames) < 115:
        surnames.add(surname(rng))
    surnames = sorted(surnames)
    rng.shuffle(surnames)
    list_sn, ent_sn, fut_sn = surnames[:40], surnames[40:55], surnames[55:58]
    cust_sn, firm_sn = surnames[58:80], surnames[80:115]

    # --- List entries ------------------------------------------------------------
    entries = []
    for i, sn in enumerate(list_sn, 1):
        if i % 5 == 0:
            key = rng.choice(list(ABD))
            first_key, first = key, rng.choice(ABD[key])
        else:
            first_key, first = given(rng)
        middle_key, middle = given(rng, rng.choice(MALE))
        art = rng.choice(["", "", "Al-", "El "])
        aliases = []
        if i % 3 == 0:
            aliases.append(f"Abu {given(rng, rng.choice(MALE))[1]} {sn}")
        if i % 4 == 0:
            aliases.append(f"{sn} {first}")
        full = dob(rng)
        entries.append({
            "list_id": f"FCL-{i:04d}", "type": "individual", "program": program(rng),
            "primary_name": f"{first} {middle} {art}{sn}".replace("  ", " "),
            "aliases": aliases, "dob": rng.choice([full, full, full[:4], ""]),
            "nationality": rng.choice(NAT),
            "id_numbers": [f"P{rng.randint(1000000, 9999999)}"] if i % 3 == 1 else [],
            "_meta": (first_key, first, middle_key, middle, sn, full),
        })
    for j, sn in enumerate(ent_sn, 41):
        act, legal = rng.choice(ACTIVITY), rng.choice(LEGAL)
        art = rng.choice(["", "", "Al-", "El "])
        entries.append({
            "list_id": f"FCL-{j:04d}", "type": "entity", "program": program(rng),
            "primary_name": f"{art}{sn} {act} {legal}", "aliases": [f"{sn} {act}"] if j % 2 else [],
            "dob": "", "nationality": rng.choice(NAT[:-1]),
            "id_numbers": [f"RC-{rng.randint(100000, 999999)}"] if j % 3 == 0 else [],
            "_meta": (sn, act, legal),
        })
    future = []
    for k, sn in enumerate(fut_sn, 56):
        future.append({
            "list_id": f"FCL-{k:04d}", "type": "individual", "program": program(rng),
            "primary_name": f"{given(rng)[1]} {given(rng, rng.choice(MALE))[1]} {sn}", "aliases": [],
            "dob": "", "nationality": "", "id_numbers": [], "_meta": None,
        })

    # --- List history: ADD 2024, AMEND/REMOVE 2025, relist 2026, future events 2027
    events = []

    def event(date, action, e):
        rec = {"effective_date": date, "action": action, "list_id": e["list_id"]}
        if action != "REMOVE":
            rec.update({k: e[k] for k in ("program", "type", "primary_name", "dob", "nationality")})
            rec["aliases"] = "|".join(e["aliases"])
            rec["id_numbers"] = "|".join(e["id_numbers"])
        events.append(rec)

    added = {}
    for e in entries:
        added[e["list_id"]] = day(rng, 2024)
        event(added[e["list_id"]], "ADD", e)
    last_changed = dict(added)

    pool = entries[:]
    rng.shuffle(pool)
    amended, removed, future_removed = pool[:10], pool[10:16], pool[16:18]
    for e in amended:
        if e["type"] == "individual":
            e["aliases"] = e["aliases"] + [f"Abu {given(rng, rng.choice(MALE))[1]} {e['_meta'][4]}"]
        else:
            e["aliases"] = e["aliases"] + [f"{e['_meta'][0]} Holding"]
        last_changed[e["list_id"]] = day(rng, 2025)
        event(last_changed[e["list_id"]], "AMEND", e)
    for e in removed:
        event(day(rng, 2025), "REMOVE", e)
    relisted = removed[:2]
    for e in relisted:
        last_changed[e["list_id"]] = day(rng, 2026, last_month=10)
        event(last_changed[e["list_id"]], "ADD", e)
    for e in future_removed:
        event(day(rng, 2027), "REMOVE", e)
    for e in future:
        event(day(rng, 2027), "ADD", e)

    events.sort(key=lambda r: (r["effective_date"], r["list_id"]))
    for n, r in enumerate(events, 1):
        r["event_id"] = f"E{n:05d}"
    rng.shuffle(events)

    gone = {e["list_id"] for e in removed} - {e["list_id"] for e in relisted}
    active = [e for e in entries if e["list_id"] not in gone]

    # --- Customers -----------------------------------------------------------------
    customers, dispositions, ownership = [], [], []

    def add(ctype, name, d, nat, id_number=""):
        c = {"type": ctype, "full_name": name, "dob": d, "nationality": nat, "id_number": id_number}
        customers.append(c)
        return c

    def nat_of(e):
        n = e["nationality"] or rng.choice(NAT[:-1])
        return n.lower() if rng.random() < 0.2 else n

    # Planted near-matches (true and false) for individual entries.
    for e in entries[:40]:
        fk, f, mk, m, sn, full = e["_meta"]
        nat = nat_of(e)
        if e["id_numbers"]:
            kind = rng.choice(["id", "id_conflict"])
        else:
            kind = rng.choice(["variant", "reorder", "alias", "dob_mismatch", "partial", "joined", "extra_token"])
        f2 = rng.choice(ABD[fk]) if fk in ABD and f in ABD[fk] else rng.choice(GIVEN[fk])
        m2 = rng.choice(GIVEN[mk])
        if kind == "id" and e["id_numbers"]:  # weak name, wrong DOB, same passport
            c = add("individual", f"{m2} {sn}", dob(rng), nat, messy(rng, e["id_numbers"][0]))
        elif kind == "id_conflict" and e["id_numbers"]:  # good name, different passport
            extra = rng.choice(["", f" {given(rng, rng.choice(MALE))[1]}"])
            c = add("individual", f"{f2} {m2}{extra} {sn}", full, nat, f"P{rng.randint(1000000, 9999999)}")
        elif kind == "reorder":
            c = add("individual", f"{sn} {f2} {m2}", full, nat)
        elif kind == "alias" and e["aliases"]:
            c = add("individual", rng.choice(e["aliases"]), full, nat)
        elif kind == "dob_mismatch":
            c = add("individual", f"{f} {m} {sn}", f"{int(full[:4]) + 7}{full[4:]}", nat)
        elif kind == "partial":
            c = add("individual", f"{m2} {sn}", full, nat)
        elif kind == "extra_token":
            c = add("individual", f"{f2} {m2} {given(rng, rng.choice(MALE))[1]} {sn}", full, nat)
        elif kind == "joined":
            c = add("individual", f"{f}{m} {sn}", full, nat)
        else:
            c = add("individual", f"{f2} {m2} {rng.choice(['', 'al-', 'El-'])}{sn}", full, nat)
        if kind in ("variant", "reorder", "alias") and rng.random() < 0.6:
            dispositions.append((c, e, "after" if rng.random() < 0.5 else "before"))

    # Planted near-matches for entity entries.
    for e in entries[40:]:
        sn, act, legal = e["_meta"]
        nat = nat_of(e)
        reg = messy(rng, e["id_numbers"][0]) if e["id_numbers"] and rng.random() < 0.5 else ""
        kind = rng.choice(["legal_form", "variant", "partial", "namesake", "alias"])
        other_legal = rng.choice([x for x in LEGAL if x != legal])
        if kind == "legal_form":
            c = add("entity", f"{sn} {act} {other_legal}", "", nat, reg)
        elif kind == "partial":
            c = add("entity", f"{sn} {rng.choice([a for a in ACTIVITY if a != act])} {legal}", "", nat, reg)
        elif kind == "namesake":  # an individual who shares the company's name: never compared
            c = add("individual", f"{sn} {act}", dob(rng), nat)
        elif kind == "alias" and e["aliases"]:
            c = add("entity", f"{e['aliases'][-1]} {other_legal}", "", nat, reg)
        else:
            c = add("entity", f"{rng.choice(['Al ', 'El-', ''])}{sn} {act}", "", nat, reg)
        if c["type"] == "entity" and rng.random() < 0.5:
            dispositions.append((c, e, "after" if rng.random() < 0.5 else "before"))

    # Exact names of entries that are only listed in the future: never hits.
    for e in future:
        add("individual", e["primary_name"], dob(rng), rng.choice(NAT[:-1]))

    # Ownership scenarios: companies owned by listed parties.
    firms = iter(firm_sn)

    def firm():
        return add("entity", f"{next(firms)} {rng.choice(ACTIVITY)} {rng.choice(LEGAL)}", "", rng.choice(NAT[:-1]))

    def owns(owner, owned, pct):
        ownership.append((owner, owned, pct))

    listed = [e for e in active if e not in future_removed]
    L = rng.sample(listed, 10)
    f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11, f12, f13, f14, f15, f16 = (firm() for _ in range(16))
    owns(L[0], f1, "50")                                   # direct, exactly 50% -> blocked
    owns(L[1], f2, "49.99")                                # just below -> not blocked
    owns(L[2], f3, "30"); owns(L[3], f3, "20.5")           # aggregated across owners -> blocked
    owns(L[4], f4, "60"); owns(f4, f5, "60")               # chain: f5 blocked (not 36%)
    owns(f4, f6, "40")                                     # 40% from a blocked company -> not blocked
    owns(L[5], f7, "30"); owns(f4, f7, "25")               # direct + via blocked company -> blocked
    owns(removed[2], f8, "100")                            # owner delisted -> not blocked
    owns(removed[3], f9, "40"); owns(L[6], f9, "15")       # only 15% from active parties
    owns(future_removed[0], f10, "75")                     # removal not yet effective -> blocked
    owns(L[7], f11, "50"); owns(f11, f12, "50"); owns(f12, f11, "10")  # cycle
    owns(f13, f14, "60"); owns(f14, f13, "60")             # cycle with no listed party
    owns(relisted[0], f15, "50")                           # relisted owner -> blocked
    owns(f16, f2, "30")                                    # unlisted co-owner adds nothing
    owns(L[8], f16, "35"); owns(L[9], f16, "10")           # 45% -> not blocked

    # Filler customers.
    n_people = sum(c["type"] == "individual" for c in customers)
    while n_people < 200:
        pid = f"P{rng.randint(1000000, 9999999)}" if rng.random() < 0.3 else ""
        add("individual", f"{given(rng)[1]} {given(rng, rng.choice(MALE))[1]} {rng.choice(cust_sn)}",
            dob(rng), rng.choice(NAT[:-1]), pid)
        n_people += 1
    for _ in range(15):
        firm()

    rng.shuffle(customers)
    for i, c in enumerate(customers, 1):
        c["customer_id"] = f"C{i:05d}"

    def ref(x):
        return x["customer_id"] if "customer_id" in x else x["list_id"]

    disp_rows = []
    for c, e, when in dispositions:
        lc = last_changed[e["list_id"]]
        if when == "before":  # decision predates the entry's last change -> re-alert
            date = f"{int(lc[:4]) - 1}{lc[4:]}" if e not in amended else added[e["list_id"]]
        else:
            date = day(rng, 2026, last_month=11) if lc < "2026" else lc
        disp_rows.append({"customer_id": c["customer_id"], "list_id": e["list_id"],
                          "decision": "FALSE_POSITIVE", "decided_on": date})
    for c, e, _ in dispositions[:4]:  # escalations never suppress
        disp_rows.append({"customer_id": c["customer_id"], "list_id": e["list_id"],
                          "decision": "ESCALATED", "decided_on": day(rng, 2026, last_month=11)})
    rng.shuffle(disp_rows)
    own_rows = [{"owner_id": ref(o), "owned_id": ref(t), "percent": p} for o, t, p in ownership]
    rng.shuffle(own_rows)

    def write(name, fields, rows):
        with open(DATA / name, "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fields, extrasaction="ignore", lineterminator="\n")
            wr.writeheader()
            wr.writerows(rows)

    write("list_events.csv", ["event_id", "effective_date", "action", "list_id", "program", "type",
                              "primary_name", "aliases", "dob", "nationality", "id_numbers"], events)
    write("customers.csv", ["customer_id", "type", "full_name", "dob", "nationality", "id_number"], customers)
    write("ownership.csv", ["owner_id", "owned_id", "percent"], own_rows)
    write("dispositions.csv", ["customer_id", "list_id", "decision", "decided_on"], disp_rows)
    write("programs.csv", ["program", "threshold"], [{"program": p, "threshold": t} for p, t in PROGRAMS])


if __name__ == "__main__":
    main()
