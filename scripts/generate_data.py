"""Generates the fictional dataset in data/. Deterministic (fixed seed).

Every person, list entry and identifier is invented. Surnames are built from
random syllables so they do not correspond to real listed persons.
"""
import csv
import random
from pathlib import Path

rng = random.Random(20261201)
DATA = Path(__file__).resolve().parent.parent / "data"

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


def surname(r):
    return (r.choice(SYL) + r.choice(SYL) + r.choice(END)).capitalize()


def given(r, key=None):
    key = key or r.choice(list(GIVEN))
    return key, r.choice(GIVEN[key])


def dob(r):
    return f"{r.randint(1955, 1999)}-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}"


def main():
    surnames = set()
    while len(surnames) < 60:
        surnames.add(surname(rng))
    surnames = sorted(surnames)
    list_surnames, cust_surnames = surnames[:40], surnames[40:]

    watch = []
    for i, sn in enumerate(list_surnames, 1):
        if i % 5 == 0:
            key = rng.choice(list(ABD))
            first_key, first = key, rng.choice(ABD[key])
        else:
            first_key, first = given(rng)
        middle_key, middle = given(rng, rng.choice(MALE))
        art = rng.choice(["", "", "Al-", "El "])
        primary = f"{first} {middle} {art}{sn}".replace("  ", " ")
        aliases = []
        if i % 3 == 0:
            aliases.append(f"Abu {given(rng, rng.choice(MALE))[1]} {sn}")
        if i % 4 == 0:
            aliases.append(f"{sn} {first}")
        full = dob(rng)
        d = rng.choice([full, full, full[:4], ""])
        watch.append({
            "list_id": f"FCL-{i:04d}",
            "primary_name": primary,
            "aliases": "|".join(aliases),
            "dob": d,
            "nationality": rng.choice(NAT),
            "_meta": (first_key, first, middle_key, middle, sn, full, aliases),
        })

    customers = []

    def add(name, d, nat):
        customers.append({"customer_id": f"C{len(customers) + 1:05d}",
                          "full_name": name, "dob": d, "nationality": nat})

    # Planted near-matches (true and false) derived from list entries.
    for w in watch:
        fk, f, mk, m, sn, full, aliases = w["_meta"]
        nat = w["nationality"] or rng.choice(NAT[:-1])
        kind = rng.choice(["variant", "reorder", "alias", "dob_mismatch", "partial", "joined", "extra_token"])
        f2 = rng.choice(ABD[fk]) if fk in ABD and f in ABD[fk] else rng.choice(GIVEN[fk])
        m2 = rng.choice(GIVEN[mk])
        if kind == "variant":
            add(f"{f2} {m2} {rng.choice(['', 'al-', 'El-'])}{sn}", full, nat)
        elif kind == "reorder":
            add(f"{sn} {f2} {m2}", full, nat)
        elif kind == "alias" and aliases:
            add(aliases[0], full, nat)
        elif kind == "dob_mismatch":
            add(f"{f} {m} {sn}", f"{int(full[:4]) + 7}{full[4:]}", nat)
        elif kind == "partial":
            add(f"{m2} {sn}", full, nat)
        elif kind == "extra_token":
            add(f"{f2} {m2} {given(rng, rng.choice(MALE))[1]} {sn}", full, nat)
        else:
            add(f"{f}{m} {sn}", full, nat)

    while len(customers) < 200:
        add(f"{given(rng)[1]} {given(rng, rng.choice(MALE))[1]} {rng.choice(cust_surnames)}", dob(rng), rng.choice(NAT[:-1]))

    rng.shuffle(customers)
    for i, c in enumerate(customers, 1):
        c["customer_id"] = f"C{i:05d}"

    with open(DATA / "watchlist.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, ["list_id", "primary_name", "aliases", "dob", "nationality"],
                            extrasaction="ignore", lineterminator="\n")
        wr.writeheader()
        wr.writerows(watch)
    with open(DATA / "customers.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, ["customer_id", "full_name", "dob", "nationality"], lineterminator="\n")
        wr.writeheader()
        wr.writerows(customers)


if __name__ == "__main__":
    main()
