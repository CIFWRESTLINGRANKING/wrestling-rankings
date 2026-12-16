#!/usr/bin/env python3
"""
build_rankings_auto.py - unattended weekly rebuild of the boys boards from LIVE carank.

Run by the GitHub Action. For each boys weight it fetches the live carank page,
extracts roster+bouts, recomputes ratings, and splices the result into rankings.json.

SAFETY GUARDS (the whole point - so the job can't silently lie):
  * HONESTY GUARD: if a weight returns 0 bouts (fetch blocked / page moved / format
    changed), that weight is SKIPPED and its existing board is left untouched - the
    job never publishes an empty or half-built board. If too many weights fail, it
    exits non-zero so the Action shows red instead of committing garbage.
  * CHANGE DETECTION: the caller (workflow) only commits if rankings.json actually
    changed, so a frozen/FINAL carank produces no commits (no fake "updated" noise).
  * STAMP: writes 'generated' (UTC) and 'source' so the live JSON always tells the
    truth about when and from what it was last built.

Usage:  python3 build_rankings_auto.py [path/to/rankings.json]
Exit codes: 0 = ok (built or legitimately unchanged), 1 = too many weights failed.
"""
import copy, json, os, sys, datetime
import carank_auto as A
from fargo_step import apply_fargo_moves  # preseason Fargo projection
from grad_overrides import is_graduated  # manual Class-of-2026 drops
from tournament_ingest import apply_tournaments, strip_prefix, _team_tokens, _tokens  # in-season events
from weight_overrides import apply_weight_overrides  # manual 2026-27 weights
from weight_history import apply_cut_event_weights  # weight at latest cut event (Super 32, Doc B...)

BOYS_WEIGHTS = [106, 113, 120, 126, 132, 138, 144, 150, 157, 165, 175, 190, 215, 285]
MIN_OK_WEIGHTS = 10          # require most weights to succeed or fail the run loudly
OUT = sys.argv[1] if len(sys.argv) > 1 else "rankings.json"
# FROZEN 2026-11-26. carank went live for 2026-27, and its early-season pages
# list only 1-9 wrestlers per weight. Replacing each boys board with those rosters
# threw away every rating built from 2025-26 carank, CAUSAW, Fargo and the fall
# tournaments (boards fell from 374 rows to 165). Until carank's 2026-27 bouts are
# folded in as rating periods ON TOP OF the existing ratings, boys boards are not
# replaced from carank: the base snapshot (rankings_base.json) stands, and
# tournaments/ are applied on top of it as before. True restores the old behaviour.
REPLACE_BOARDS_FROM_CARANK = False
# Pre-tournament snapshot (carank boys + girls + Fargo projection, NO tournament
# results). Boards not rebuilt from carank this run (girls, skipped weights) are
# taken from HERE, never from rankings.json, so tournament results can't be
# applied twice.
BASE = os.path.join(os.path.dirname(os.path.abspath(OUT)), "rankings_base.json")

# The site widget labels grades 9-12 as FR/SO/JR/SR and prints anything else as
# "G" + value, so published grades are numbers.
GRADE_NUM = {"fr": 9, "so": 10, "jr": 11, "sr": 12}
# rankings_base.json is frozen at carank's 2025-26 final, so its grades are last
# season's: move each up one year (Jeff, 2026-12-15). Live 2026-27 carank rosters
# already carry this season's grade, so nothing is added if the freeze is lifted.
BASE_GRADE_BUMP = 0 if REPLACE_BOARDS_FROM_CARANK else 1


def load_season_grades(folder):
    """tournaments/grades_2026_27.txt: this season's grade for wrestlers who came
    in from tournament results, which carry no grade. name -> [(grade, team words)]"""
    path, out = os.path.join(folder, "grades_2026_27.txt"), {}
    if os.path.exists(path):
        for l in open(path, encoding="utf-8"):
            f = [x.strip() for x in l.split("#")[0].split("|")]
            if len(f) == 3 and f[1].lower() in GRADE_NUM:
                out.setdefault(" ".join(_tokens(f[0])), []).append(
                    (GRADE_NUM[f[1].lower()], _team_tokens(f[2])))
    return out


def clean_for_site(data, folder):
    """Published file only (rankings_base.json keeps carank's text): this season's
    grades as numbers, and line breaks inside carank team names collapsed."""
    season = load_season_grades(folder)
    for b in data["weights"]:
        for r in b["wrestlers"]:
            g = GRADE_NUM.get(str(r.get("grade") or "").strip().lower())
            if g:
                r["grade"] = min(12, g + BASE_GRADE_BUMP)
            elif b["gender"] == "boys":
                tt = _team_tokens(r.get("team", ""))
                hit = {n for n, t in season.get(" ".join(_tokens(r["name"])), []) if t & tt}
                r["grade"] = hit.pop() if len(hit) == 1 else ""
    for r in [w for b in data["weights"] for w in b["wrestlers"]] + data.get("watch", []):
        for k in ("name", "team"):
            r[k] = " ".join((r.get(k) or "").split())


def main():
    data = json.load(open(BASE if os.path.exists(BASE) else OUT, encoding="utf-8"))
    by_key = {(b["gender"], b["weight"]): b for b in data["weights"]}

    ok, failed, total_bouts = [], [], 0
    if not REPLACE_BOARDS_FROM_CARANK:
        print("carank board replacement is FROZEN (REPLACE_BOARDS_FROM_CARANK = False): "
              "boys boards come from rankings_base.json, not live carank rosters.")
    for wt in (BOYS_WEIGHTS if REPLACE_BOARDS_FROM_CARANK else []):
        try:
            rows, n_bouts, n_roster = A.board_auto(wt)
        except Exception as e:
            failed.append((wt, f"fetch/parse error: {e}"))
            print(f"  {wt:>3}: FAIL - {e}")
            continue
        if n_bouts == 0 or not rows:
            failed.append((wt, "0 bouts (blocked/empty/format change)"))
            print(f"  {wt:>3}: SKIP - 0 bouts; leaving existing board untouched")
            continue
        key = ("boys", wt)
        if key in by_key:
            by_key[key]["wrestlers"] = rows
        else:
            data["weights"].append({"gender": "boys", "weight": wt, "wrestlers": rows})
        total_bouts += n_bouts
        ok.append(wt)
        print(f"  {wt:>3}: ok - {n_roster} roster, {n_bouts} bouts, {len(rows)} shown")

    if REPLACE_BOARDS_FROM_CARANK and len(ok) < MIN_OK_WEIGHTS:
        print(f"\nHONESTY GUARD TRIPPED: only {len(ok)}/{len(BOYS_WEIGHTS)} weights "
              f"succeeded (need >= {MIN_OK_WEIGHTS}). NOT writing rankings.json.")
        print("Failures:", failed)
        return 1

    # Drop manually-confirmed graduated seniors BEFORE the Fargo step --
    # carank grade data is wrong for some (Malinconico shows Jr), so the
    # grade filter alone lets them back onto every rebuild (see run #2).
    for b in data["weights"]:
        if b["gender"] == "boys":
            for w in b["wrestlers"]:
                w["name"] = strip_prefix(w["name"])
            b["wrestlers"] = [w for w in b["wrestlers"]
                              if not is_graduated(w["name"])]
    
    # Preseason Fargo projection: weight moves + credential seeding
    # (fargo_weights.py / fargo_step.py). Idempotent; self-sunsets once
    # live carank lists wrestlers at their new weights.
    boys = {b["weight"]: b["wrestlers"] for b in data["weights"]
            if b["gender"] == "boys"}
    boys, _fargo_report = apply_fargo_moves(boys)
    for b in data["weights"]:
        if b["gender"] == "boys":
            b["wrestlers"] = boys[b["weight"]]
    
    # Weight at the latest CUT event (files tagged '# weight_signal: cut',
    # see weight_history.py). Up or down; >2 classes logged, not applied.
    # Runs after Fargo, before manual overrides (which win). A problem here
    # must never block the rebuild, so it is logged and skipped.
    try:
        apply_cut_event_weights(data, folder=os.path.join(
            os.path.dirname(os.path.abspath(OUT)), "tournaments"))
    except Exception as e:
        print(f"CUT EVENT: skipped - {type(e).__name__}: {e}")

    # In-season tournaments (tournaments/*.tsv) are re-applied on EVERY build,
    # on top of the carank base, so a weekly rebuild can no longer erase them.
    # Manual weight placements (weight_overrides.py) win over carank + Fargo.
    apply_weight_overrides(data)

    base = copy.deepcopy(data)
    base.pop("watch", None); base.pop("watch_notes", None); base.pop("tournaments", None)
    apply_tournaments(data, folder=os.path.join(os.path.dirname(os.path.abspath(OUT)),
                                                "tournaments"))

    clean_for_site(data, os.path.join(os.path.dirname(os.path.abspath(OUT)), "tournaments"))
    data["generated"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    data["source"] = ("carank.neocities.org (automated) + tournament results in "
                      "tournaments/ (Boutboard)")
    json.dump(base, open(BASE, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    json.dump(data, open(OUT, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(f"\nWrote {OUT}: {len(ok)} weights updated, {total_bouts} total bouts, "
          f"{len(failed)} skipped.")
    if failed:
        print("Skipped (left untouched):", failed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
