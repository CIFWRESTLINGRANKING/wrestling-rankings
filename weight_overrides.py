"""
weight_overrides.py - manual 2026-27 weight placements, set by Jeff.

A wrestler listed here is moved to the given board on every build (after the
Fargo projection step, before tournaments are applied). Unlike a Fargo move
he is NOT a 'proj' arrival: he becomes a native of the new board and is
placed by rating, because this is a confirmed placement, not a projection.
Idempotent: a wrestler already on the target board is left alone.
Matching ignores case, accents, spacing and carank's HM/- prefixes.

NEWEST WINS (Jeff, 2026-12-21): a placement here holds only until a newer cut
event. If the wrestler's latest cut event (weight_history.py) is dated AFTER the
day the placement was set (SET_ON below), the cut event decides his weight and
this line is skipped. A placement set on or after the cut event still wins.
"""
import re
import unicodedata

# (gender, name) -> weight
OVERRIDES = {
    ("boys", "Paul Ruiz"): 132,     # Jeff, 2026-10-31: Buchanan, 132 for now (wrestled 132 at Super 32; may go 138)
    ("boys", "Jesse Grajeda"): 150,  # Jeff, 2026-10-31: St. John Bosco, going up to 150
    ("boys", "Christopher Arreola"): 157,  # Jeff, 2026-10-31: Clovis North, going up to 157
    ("boys", "Adan Castillo"): 215,  # Jeff, 2026-10-31: Clovis, stays 215 (wrestled 285 at Super 32)
    ("boys", "Artasam Feizi"): 126,  # Jeff, 2026-11-02: Bay Area Dragons, hold at 126 (wrestled 120 at World Challenge, not a cut event)
    ("boys", "Bryce Dacoco"): 120,  # 2026-11-02: Vasky Bros, held at entry weight (wrestled 126 at SCWAY Fall Classic, not a cut event)
    ("boys", "Frank Lopez"): 138,   # 2026-11-02: The Empire, held at entry weight (wrestled 144 at SCWAY Fall Classic, not a cut event)
    ("boys", "Tyler Sweet"): 132,   # Jeff, 2026-12-19: Clovis North, 132 this season (carank 106; won Arballo 132, CalGrappler #4 / SI #25 at 132)
    ("boys", "Jorge Rios"): 126,    # Jeff, 2026-12-19: St John Bosco, 126 (SI ranks him at 126; wrestled 132 at Cossarek and Reno)
    ("boys", "Elias Castaneda"): 138,  # Jeff, 2026-12-19: Bella Vista, 138 (wrestled 138 at Zinkin, Gilroy, Fall Classic, World Challenge; 132 at Super 32)
    ("boys", "Wyatt Carnrite"): 126,  # Jeff, 2026-12-21: Poway, 126 (wrestled 126 at Reno; 3 classes from carank 106)
    ("boys", "Mason McDonnell"): 190,  # Jeff, 2026-12-21: Fountain Valley, 190 (wrestled 190 at Zinkin; 3 classes from 157)
    ("boys", "Jack Giangrasso"): 157,  # Jeff, 2026-12-21: Vacaville, 157 (wrestled 157 at Zinkin; 3 classes from 138)
    ("boys", "Jackson Humphrey"): 150,  # Jeff, 2026-12-21: Sultana, 150 (wrestled 150 at Super 32 Greensboro; 4 classes from 126)
    ("boys", "Francois Ngambia"): 215,  # Jeff, 2026-12-21: Clovis North (also printed Landry Ngambia), 215 (every bout this season at 215: Gilroy, World Challenge, Clovis West, Arballo, James Riddle; carank 165)
    ("boys", "Maximus Torrez"): 132,  # Jeff, 2026-12-21: Gilroy, 132, the lightest he has wrestled this season (132 Gilroy, 138 Arballo, 150 Webber Lawson; carank 126); no cut event yet
    ("boys", "Vincent Peyron"): 138,  # Jeff, 2026-12-21: Mission Oak, 138 for now (all 9 bouts this season at 138: Arballo, Cal Classic; carank 126). a newer cut event (Doc B) will replace this
}


# Day each placement above was set. Compared with cut-event dates (newest wins).
SET_ON = {
    ("boys", "Paul Ruiz"): "2026-10-31",
    ("boys", "Jesse Grajeda"): "2026-10-31",
    ("boys", "Christopher Arreola"): "2026-10-31",
    ("boys", "Adan Castillo"): "2026-10-31",
    ("boys", "Artasam Feizi"): "2026-11-02",
    ("boys", "Bryce Dacoco"): "2026-11-02",
    ("boys", "Frank Lopez"): "2026-11-02",
    ("boys", "Tyler Sweet"): "2026-12-19",
    ("boys", "Jorge Rios"): "2026-12-19",
    ("boys", "Elias Castaneda"): "2026-12-19",
    ("boys", "Wyatt Carnrite"): "2026-12-21",
    ("boys", "Mason McDonnell"): "2026-12-21",
    ("boys", "Jack Giangrasso"): "2026-12-21",
    ("boys", "Jackson Humphrey"): "2026-12-21",
    ("boys", "Francois Ngambia"): "2026-12-21",
    ("boys", "Maximus Torrez"): "2026-12-21",
    ("boys", "Vincent Peyron"): "2026-12-21",
}


def set_on(gender, name):
    """Day the placement for this wrestler was set ('' if none or undated)."""
    for (g, n), d in SET_ON.items():
        if g == gender and _norm(n) == _norm(name):
            return d
    return ""


def _norm(n):
    n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode()
    n = re.sub(r"^\s*(?:HM|-)\s+", "", n)
    return re.sub(r"\s+", " ", n.lower()).strip()


def apply_weight_overrides(data, verbose=True):
    boards = {(b["gender"], b["weight"]): b["wrestlers"] for b in data["weights"]}
    for (gender, name), target in OVERRIDES.items():
        key = _norm(name)
        if (gender, target) not in boards:
            print(f"WEIGHT OVERRIDE: no {gender} {target} board; skip {name}")
            continue
        found = [(w, r) for (g, w), rows in boards.items() if g == gender
                 for r in rows if _norm(r["name"]) == key]
        if not found:
            if verbose:
                print(f"WEIGHT OVERRIDE: {name} not on any {gender} board; nothing to move")
            continue
        if len(found) > 1:
            # keep the copy already at the target (or the first), drop the rest
            keep = next((x for x in found if x[0] == target), found[0])
            for w, r in found:
                if r is not keep[1]:
                    boards[(gender, w)].remove(r)
            found = [keep]
        cur, row = found[0]
        cut_date = row.get("cut_event_date", "")
        if cut_date and cut_date > SET_ON.get((gender, name), ""):
            if verbose:
                print(f"WEIGHT OVERRIDE: {name}: skipped, cut event {cut_date} is newer than "
                      f"this placement ({SET_ON.get((gender, name), 'undated')}); stays {cur}")
            continue
        if cur == target:
            continue
        boards[(gender, cur)].remove(row)
        for k in ("proj", "origin_weight", "seed_reason"):
            row.pop(k, None)
        row["weight_source"] = "manual"
        dest = boards[(gender, target)]
        # place by rating
        pos = next((i for i, r in enumerate(dest) if r["rating"] < row["rating"]), len(dest))
        dest.insert(pos, row)
        for rows in (boards[(gender, cur)], dest):
            for n, r in enumerate(rows, 1):
                r["rank"] = n
        if verbose:
            print(f"WEIGHT OVERRIDE: {row['name']}: {cur} -> {target} (#{pos + 1})")
    return data
